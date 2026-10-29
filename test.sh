#!/bin/zsh
# Runs the package tests. With only the Command Line Tools (no Xcode), Swift Testing lives outside the default search paths.
set -e
cd "$(dirname "$0")"
D=/Library/Developer/CommandLineTools/Library/Developer
if [[ -d $D/Frameworks/Testing.framework ]] && ! xcode-select -p | grep -q Xcode.app; then
  exec swift test -Xswiftc -F -Xswiftc $D/Frameworks -Xlinker -F -Xlinker $D/Frameworks \
    -Xlinker -rpath -Xlinker $D/Frameworks -Xlinker -rpath -Xlinker $D/usr/lib "$@"
fi
exec swift test "$@"
