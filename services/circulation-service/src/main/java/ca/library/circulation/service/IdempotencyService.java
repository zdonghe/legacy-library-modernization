package ca.library.circulation.service;

import ca.library.circulation.domain.IdempotencyKeyEntity;
import ca.library.circulation.domain.IdempotencyKeyRepository;
import ca.library.circulation.web.DomainException;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.ObjectMapper;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Instant;
import java.util.HexFormat;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Supplier;

/**
 * Stores and replays responses for Idempotency-Key protected mutations.
 * The idempotency record, domain change, outbox row and catalog reservation
 * are committed in one local transaction; rollback triggers catalog compensation.
 */
@Service
public class IdempotencyService {
    private final IdempotencyKeyRepository repository;
    private final ObjectMapper objectMapper;
    private final TransactionTemplate transactionTemplate;
    private final ConcurrentHashMap<String, Object> keyLocks = new ConcurrentHashMap<>();

    public IdempotencyService(IdempotencyKeyRepository repository, ObjectMapper objectMapper,
                              PlatformTransactionManager transactionManager) {
        this.repository = repository;
        this.objectMapper = objectMapper;
        this.transactionTemplate = new TransactionTemplate(transactionManager);
    }

    public <T> IdempotentResponse<T> execute(String key, String operation, Object request, Class<T> responseType,
                                             int successStatus, Supplier<T> action) {
        if (key == null || key.isBlank()) {
            throw new DomainException(400, "VALIDATION_ERROR", "Idempotency-Key must not be blank");
        }
        if (key.length() > 128) {
            throw new DomainException(400, "VALIDATION_ERROR", "Idempotency-Key must be at most 128 characters");
        }
        String requestHash = hash(operation, request);
        Object lock = keyLocks.computeIfAbsent(key, k -> new Object());
        try {
            synchronized (lock) {
                try {
                    IdempotentResponse<T> result = transactionTemplate.execute(status -> {
                        Optional<IdempotencyKeyEntity> existing = repository.findById(key);
                        if (existing.isPresent()) {
                            return replay(existing.get(), operation, requestHash, responseType);
                        }
                        T body = action.get();
                        String json = serialize(body);
                        repository.saveAndFlush(new IdempotencyKeyEntity(key, operation, requestHash,
                                successStatus, json, Instant.now()));
                        return new IdempotentResponse<>(successStatus, body, false);
                    });
                    if (result == null) {
                        throw new IllegalStateException("Idempotent transaction returned no result");
                    }
                    return result;
                } catch (DataIntegrityViolationException race) {
                    // Another instance committed the same key first; our transaction rolled back
                    // (including catalog compensation) and we replay the stored response.
                    IdempotentResponse<T> result = transactionTemplate.execute(status -> {
                        IdempotencyKeyEntity existing = repository.findById(key)
                                .orElseThrow(() -> new IllegalStateException("Idempotency key conflict without stored row"));
                        return replay(existing, operation, requestHash, responseType);
                    });
                    if (result == null) {
                        throw new IllegalStateException("Idempotent replay returned no result");
                    }
                    return result;
                }
            }
        } finally {
            keyLocks.remove(key, lock);
        }
    }

    private <T> IdempotentResponse<T> replay(IdempotencyKeyEntity entity, String operation, String requestHash,
                                             Class<T> responseType) {
        if (!entity.getOperation().equals(operation) || !entity.getRequestHash().equals(requestHash)) {
            throw new DomainException(409, "IDEMPOTENCY_KEY_CONFLICT",
                    "Idempotency-Key was already used with a different operation or request payload");
        }
        try {
            T body = objectMapper.readValue(entity.getResponseBody(), responseType);
            return new IdempotentResponse<>(entity.getResponseStatus(), body, true);
        } catch (JacksonException e) {
            throw new IllegalStateException("Stored idempotency response cannot be deserialized", e);
        }
    }

    private String serialize(Object body) {
        try {
            return objectMapper.writeValueAsString(body);
        } catch (JacksonException e) {
            throw new IllegalStateException("Response cannot be serialized for idempotency", e);
        }
    }

    private String hash(String operation, Object request) {
        try {
            String payload = operation + "|" + objectMapper.writeValueAsString(request);
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            return HexFormat.of().formatHex(digest.digest(payload.getBytes(StandardCharsets.UTF_8)));
        } catch (JacksonException | NoSuchAlgorithmException e) {
            throw new IllegalStateException("Cannot hash idempotent request", e);
        }
    }

    public record IdempotentResponse<T>(int status, T body, boolean replayed) {
    }
}
