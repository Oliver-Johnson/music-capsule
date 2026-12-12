"""Music Capsule for Linux.

A small glass capsule that floats at the top of the screen and controls
whatever music app is playing, through MPRIS (the D-Bus interface Linux
music apps and browsers use for media keys). See linux/README.md.
"""

# The release version (major.minor.patch). Keep it the same as Version in
# src/Program.cs: the Build workflow checks that they match.
VERSION = "1.0.0"

APP_NAME = "Music Capsule"
# Also the D-Bus name a running capsule owns, and the name of its .desktop
# file. D-Bus names can't contain hyphens, hence the underscore.
APP_ID = "io.github.Oliver_Johnson.MusicCapsule"
