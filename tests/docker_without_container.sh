#!/bin/sh
# A docker that answers but has no container: `ps` succeeds, every call about a container fails.
[ "$1" = ps ]
