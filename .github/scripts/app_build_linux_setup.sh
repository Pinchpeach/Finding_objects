#!/usr/bin/env bash
# Prepare an AlmaLinux 9 container for the Linux build of the desktop app (2.73.1): Python 3.11 in a virtual environment, Rust, and the X11 / Qt
# system libraries.  PyInstaller copies the libraries it finds here into the bundle, so the app also needs fewer packages on the user's system.
# Why AlmaLinux 9: v2/app/packaging/check_glibc.py.  Used by build-app.yml; prints the folder of the environment's programs on the last line.
#   bash .github/scripts/app_build_linux_setup.sh /opt/appbuild
set -euo pipefail
venv="$1"
dnf -q -y install python3.11 python3.11-devel gcc cargo git zip binutils which findutils \
  glib2 libxkbcommon libxkbcommon-x11 xcb-util-cursor xcb-util-image xcb-util-keysyms xcb-util-renderutil xcb-util-wm libX11-xcb libXext libXrandr \
  fontconfig freetype dejavu-sans-fonts dbus-libs mesa-libGL mesa-libEGL xorg-x11-server-Xvfb xorg-x11-xauth >&2
python3.11 -m venv "$venv" >&2
"$venv/bin/python" -m pip install -q --upgrade pip >&2
echo "$venv/bin"
