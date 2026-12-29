package coherence;

/**
 * What the caller may do with a cached artifact after validation.
 *
 * <ul>
 *   <li>{@code SERVE} - use the artifact as-is.</li>
 *   <li>{@code BYPASS} - do not use it for this request; regenerate or route
 *       elsewhere. The entry may still be valid for another deployment.</li>
 *   <li>{@code EVICT} - do not use it and remove it; it is stale, expired,
 *       or derived from deleted data.</li>
 *   <li>{@code DENY} - refuse the request or action. Used for authorization
 *       failures and for fail-closed cases (sensitive data or an access
 *       grant when current state cannot be verified).</li>
 * </ul>
 */
public enum Outcome {
    SERVE,
    BYPASS,
    EVICT,
    DENY
}
