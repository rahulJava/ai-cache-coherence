package coherence;

/** Why the artifact is being read. Actions fail closed; answers may bypass. */
public enum Purpose {
    ANSWER,
    REFUND,
    TOOL_ACTION
}
