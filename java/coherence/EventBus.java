package coherence;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;

/**
 * A minimal invalidation bus with the failure modes of a real one built in:
 * events can be delayed until a later {@link #tick(long)}, dropped with
 * {@link #drop(String)}, published twice, or delivered out of sequence.
 * Subscribers (see {@link ArtifactCache#onEvent}) are responsible for
 * deduplicating by event id and ignoring non-monotonic versions.
 */
public final class EventBus {
    private record Scheduled(InvalidationEvent event, long deliverAt) {
    }

    private final List<Consumer<InvalidationEvent>> subscribers = new ArrayList<>();
    private final List<Scheduled> pending = new ArrayList<>();
    private final Set<String> droppedEventIds = new HashSet<>();

    public void subscribe(Consumer<InvalidationEvent> subscriber) {
        subscribers.add(subscriber);
    }

    /** Delivers immediately, unless the event was marked dropped. */
    public void publish(InvalidationEvent event) {
        if (!droppedEventIds.contains(event.eventId())) {
            deliver(event);
        }
    }

    /** Queues the event for delivery at or after {@code deliverAt} on tick. */
    public void publishDelayed(InvalidationEvent event, long deliverAt) {
        pending.add(new Scheduled(event, deliverAt));
    }

    /** Marks an event as lost in transit; it will never be delivered. */
    public void drop(String eventId) {
        droppedEventIds.add(eventId);
        pending.removeIf(s -> s.event().eventId().equals(eventId));
    }

    /** Delivers every queued event due at {@code now}; returns the count. */
    public int tick(long now) {
        List<Scheduled> due = new ArrayList<>();
        pending.removeIf(s -> {
            if (s.deliverAt() <= now) {
                due.add(s);
                return true;
            }
            return false;
        });
        int delivered = 0;
        for (Scheduled s : due) {
            if (!droppedEventIds.contains(s.event().eventId())) {
                deliver(s.event());
                delivered++;
            }
        }
        return delivered;
    }

    public int pendingCount() {
        return pending.size();
    }

    private void deliver(InvalidationEvent event) {
        for (Consumer<InvalidationEvent> subscriber : subscribers) {
            subscriber.accept(event);
        }
    }
}
