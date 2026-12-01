"""Cut a CI job log down to the part an LLM needs to see.

Free-tier rate limits are measured in tokens per minute, so the bot sends only
the step that failed, with GitHub timestamps removed and long output trimmed to
its start (the command and first errors) and end (tracebacks and summaries).
"""

import re

GROUP_PREFIX = "##[group]Run "
EXIT_ERROR = "##[error]Process completed with exit code"
ANNOTATION = re.compile(r"^##\[(error|warning|notice)\]")
# GitHub job logs downloaded from the API prefix every line with a timestamp.
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z ?", re.MULTILINE)
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def clean(log: str) -> str:
    return ANSI.sub("", TIMESTAMP.sub("", log))


def failing_step(log: str) -> tuple[str, str]:
    """Return (command, output) of the step that failed.

    That is the last `Run` step before GitHub's "Process completed with exit code"
    error. Cleanup steps that run afterwards ("Post job cleanup") are ignored, and
    so is the step header (the command echo, shell and env lines before ##[endgroup]).
    If the log has no GitHub step markers, the whole log is returned as output.
    """
    lines = clean(log).splitlines()
    errors = [i for i, line in enumerate(lines) if line.startswith(EXIT_ERROR)]
    end = errors[-1] if errors else len(lines)
    starts = [i for i in range(end) if lines[i].startswith(GROUP_PREFIX)]
    if not starts:
        return "", "\n".join(lines)
    first = starts[-1]
    command = lines[first].removeprefix(GROUP_PREFIX)
    header_end = next((i for i in range(first + 1, end) if lines[i].startswith("##[endgroup]")), first)
    body = []
    for line in lines[header_end + 1 : end]:
        if line.startswith(("##[group]", "##[endgroup]")):
            continue
        # Keep annotations such as "##[error]Missing file" but without the marker.
        body.append(ANNOTATION.sub(r"\1: ", line))
    return command, "\n".join(body).strip("\n")


def trim(text: str, max_chars: int) -> str:
    """Keep the start and end of `text`, dropping the middle if it is too long.

    The end gets the larger share because pytest and pip put the summary last.
    """
    if len(text) <= max_chars:
        return text
    head_chars = max_chars // 4
    head = text[:head_chars].rsplit("\n", 1)[0]
    tail = text[-(max_chars - head_chars) :].split("\n", 1)[-1]
    omitted = text.count("\n") - head.count("\n") - tail.count("\n")
    return f"{head}\n\n[... {omitted} lines omitted ...]\n\n{tail}"
