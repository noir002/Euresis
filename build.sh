#!/usr/bin/env bash
# Build script for Render/Railway-style platforms that run one shell command before
# starting the app. Exits on the first failure so a broken build never goes live.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate
