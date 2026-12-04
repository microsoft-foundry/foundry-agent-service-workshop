FROM node:24-alpine
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000 \
    CATALOG_FILE=/app/data/catalog.json
WORKDIR /app
COPY --chown=node:node package.json openapi.json ./
COPY --chown=node:node src ./src
COPY --chown=node:node data ./data
USER node
EXPOSE 3000
STOPSIGNAL SIGTERM
CMD ["node", "src/server.js"]
