package ca.library.catalog.api;

public record BookAvailabilityResponse(Integer bookId, Integer copiesAvailable, boolean available) {
}
