#!/usr/bin/env bash
# Build, compile the dependency-free test harness, and run it.
# Exits non-zero if any check fails. Requires JDK 21.
set -euo pipefail

cd "$(dirname "$0")/.."   # repository root

bash java/build.sh

find_jdk() {
    if [ -n "${JAVA_HOME:-}" ] && [ -x "$JAVA_HOME/bin/javac" ]; then
        echo "$JAVA_HOME/bin"; return
    fi
    if command -v javac >/dev/null 2>&1; then
        dirname "$(command -v javac)"; return
    fi
    for candidate in "$HOME"/workspace/tools/jdk-*/bin; do
        if [ -x "$candidate/javac" ]; then echo "$candidate"; return; fi
    done
    echo "error: no JDK found. See java/README.md." >&2
    exit 1
}

JDK_BIN="$(find_jdk)"
find tests -name '*.java' > java/out/test-sources.txt
"$JDK_BIN/javac" -cp java/out -d java/out @java/out/test-sources.txt
"$JDK_BIN/java" -cp java/out coherence.CoherenceTests
