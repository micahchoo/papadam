# The same Node as in development: an older npm does not accept the lock file
FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --quiet
COPY . .
RUN npm run build

FROM nginx:stable-alpine
COPY --from=build /app/build /usr/share/nginx/html
COPY <<'EOF' /etc/nginx/conf.d/default.conf
server {
    listen 80;
    root /usr/share/nginx/html;
    access_log off;  # addresses such as /guest/… hold a secret

    gzip on;
    gzip_types text/plain text/css application/javascript application/json image/svg+xml;

    # The name of each file here holds a hash, so it never changes. A file of an
    # older version is missing, and must not be answered with the page.
    location /_app/immutable/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
        try_files $uri =404;
    }

    # The rest keeps its name in a new version: the browser asks each time
    location / {
        add_header Cache-Control "no-cache";
        try_files $uri /index.html;
    }
}
EOF
EXPOSE 80
