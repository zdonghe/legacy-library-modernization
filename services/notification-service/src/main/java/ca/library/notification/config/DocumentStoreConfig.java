package ca.library.notification.config;

import ca.library.notification.store.CloudantDocumentRepository;
import ca.library.notification.store.DocumentStore;
import ca.library.notification.store.MongoDocumentRepository;
import tools.jackson.databind.ObjectMapper;
import com.mongodb.client.MongoClient;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.client.RestClient;

@Configuration
public class DocumentStoreConfig {

    @Bean
    @ConditionalOnProperty(name = "document.store.mode", havingValue = "mongo", matchIfMissing = true)
    DocumentStore mongoDocumentStore(MongoClient mongoClient,
                                     @Value("${document.store.mongo.notifications-db:library_notifications}") String notificationsDb,
                                     @Value("${document.store.mongo.audit-db:library_audit}") String auditDb) {
        return new MongoDocumentRepository(mongoClient, notificationsDb, auditDb);
    }

    @Bean
    @ConditionalOnProperty(name = "document.store.mode", havingValue = "cloudant")
    DocumentStore cloudantDocumentStore(RestClient.Builder builder, ObjectMapper objectMapper,
                                        @Value("${cloudant.url}") String cloudantUrl,
                                        @Value("${cloudant.auth-header:}") String authHeader,
                                        @Value("${cloudant.bearer-token:}") String bearerToken,
                                        @Value("${cloudant.notifications-db:library_notifications}") String notificationsDb,
                                        @Value("${cloudant.audit-db:library_audit}") String auditDb) {
        if (cloudantUrl == null || cloudantUrl.isBlank()) {
            throw new IllegalStateException("CLOUDANT_URL must be set when DOCUMENT_STORE_MODE=cloudant");
        }
        String header = authHeader == null || authHeader.isBlank() ? "Bearer " + bearerToken : authHeader;
        RestClient client = builder.baseUrl(cloudantUrl)
                .defaultHeader("Authorization", header)
                .build();
        return new CloudantDocumentRepository(client, objectMapper, notificationsDb, auditDb);
    }
}
