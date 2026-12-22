FROM node:24-bookworm-slim
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json ./
RUN npm install --no-audit --no-fund --ignore-scripts
COPY app app
COPY next.config.mjs server.mjs resize-covers.mjs ./
ARG NEXT_PUBLIC_STATIC_COVERS=0
RUN npm run build
ENV NODE_ENV=production
USER node
CMD ["node", "server.mjs"]
