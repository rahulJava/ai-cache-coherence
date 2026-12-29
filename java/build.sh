#!/usr/bin/env bash
# Compile the Java reference implementation and examples.
# Plain javac, no external dependencies. Requires JDK 21.
set -euo pipefail

cd "$(dirname "$0")/.."   # repository root

find_jdk() {
    if [ -n "${JAVA_HOME:-}" ] && [ -x "$JAVA_HOME/bin/javac" ]; then
        echo "$JAVA_HOME/bin"; return
    fi
    if command -v javac >/dev/null 2>&1; then
        dirname "$(command -v javac)"; return
    fi
    echo "error: no JDK found. Install Temurin JDK 21 and set JAVA_HOME or put javac on PATH." >&2
    echo "See java/README.md for download instructions." >&2
    exit 1
}

JDK_BIN="$(find_jdk)"
echo "Using javac: $JDK_BIN/javac"
"$JDK_BIN/javac" -version

mkdir -p java/out
find java/coherence examples -name '*.java' > java/out/sources.txt
"$JDK_BIN/javac" -d java/out @java/out/sources.txt
echo "Compiled $(wc -l < java/out/sources.txt | tr -d ' ') source files to java/out"
