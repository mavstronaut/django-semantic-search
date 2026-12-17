#!/bin/sh
set -e

python manage.py migrate --noinput
if [ "${LOAD_DEMO_CORPUS:-true}" = "true" ]; then
    python manage.py load_demo_corpus
fi

exec "$@"
