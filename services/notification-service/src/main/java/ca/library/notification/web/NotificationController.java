package ca.library.notification.web;

import ca.library.notification.api.NotificationDtos.MarkReadRequest;
import ca.library.notification.api.NotificationDtos.NotificationResponse;
import ca.library.notification.api.NotificationDtos.PagedNotificationsResponse;
import ca.library.notification.service.NotificationService;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.security.core.Authentication;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/notifications")
@Validated
public class NotificationController {
    private final NotificationService notificationService;

    public NotificationController(NotificationService notificationService) {
        this.notificationService = notificationService;
    }

    @GetMapping
    public PagedNotificationsResponse listAll(
            @RequestParam(required = false) Integer memberId,
            @RequestParam(defaultValue = "0") @Min(0) int page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(50) int size) {
        return notificationService.listNotifications(memberId, page, size);
    }

    @GetMapping("/me")
    public PagedNotificationsResponse listMine(
            Authentication authentication,
            @RequestParam(defaultValue = "0") @Min(0) int page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(50) int size) {
        int memberId = MemberIdentity.requireMemberId(authentication);
        return notificationService.listNotifications(memberId, page, size);
    }

    @PatchMapping("/{id}/read")
    public NotificationResponse markRead(@PathVariable String id,
                                         @Valid @RequestBody MarkReadRequest request,
                                         Authentication authentication) {
        boolean librarian = authentication.getAuthorities().stream()
                .anyMatch(a -> "ROLE_LIBRARIAN".equals(a.getAuthority()));
        Integer memberId = null;
        if (!librarian) {
            memberId = MemberIdentity.requireMemberId(authentication);
        }
        return notificationService.markRead(id, request.read(), request.revision(), librarian, memberId);
    }
}
