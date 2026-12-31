FROM composer:2 AS build
RUN composer create-project laravel/laravel /app "^12.0" --no-interaction
COPY laravel/ /app/

FROM php:8.3-fpm-alpine
COPY --from=build --chown=www-data:www-data /app /var/www
