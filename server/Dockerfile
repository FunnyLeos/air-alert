# Build context is the repo root (see captain-definition), so paths start with server/
FROM node:22-alpine
WORKDIR /app
COPY server/package.json ./
RUN npm install --omit=dev
COPY server/server.js ./
ENV NODE_ENV=production PORT=80
EXPOSE 80
CMD ["node", "server.js"]
