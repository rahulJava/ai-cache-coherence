package coherence;

/**
 * Why the artifact is being read. Actions such as granting access or
 * running a tool fail closed; answers may bypass.
 */
public enum Purpose {
    ANSWER,
    ACCESS_GRANT,
    TOOL_ACTION
}
