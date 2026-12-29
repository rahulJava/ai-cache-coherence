package coherence;

/** The five derived-state caches covered by one coherence protocol. */
public enum CacheKind {
    KV_PREFIX,
    SEMANTIC_ANSWER,
    RETRIEVAL,
    AGENT_MEMORY,
    TOOL_RESULT
}
