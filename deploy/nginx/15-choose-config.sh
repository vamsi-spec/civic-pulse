#!/bin/sh
# Picks the HTTPS configuration once a certificate exists for $DOMAIN, otherwise plain HTTP.
# The official Nginx image then fills in ${DOMAIN} (20-envsubst-on-templates.sh).
set -e
mkdir -p /etc/nginx/templates
if [ -n "$DOMAIN" ] && [ -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ]; then
  cp /etc/nginx/civicpulse/https.conf.template /etc/nginx/templates/default.conf.template
  # HSTS: browsers remember to use HTTPS for this long (phase P7: 180 days unless HSTS_SECONDS is set)
  sed -i "s/\${HSTS_SECONDS}/${HSTS_SECONDS:-15552000}/g" /etc/nginx/templates/default.conf.template
  echo "civicpulse: HTTPS for $DOMAIN"
else
  cp /etc/nginx/civicpulse/http.conf.template /etc/nginx/templates/default.conf.template
  echo "civicpulse: plain HTTP (no certificate for '${DOMAIN:-no DOMAIN set}' yet)"
fi
