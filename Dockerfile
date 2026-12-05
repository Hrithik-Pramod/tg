# --- 1. build the web app ---
FROM node:22-alpine AS web
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html vite.config.js tailwind.config.js postcss.config.js ./
COPY public ./public
COPY src ./src
RUN npm run build

# --- 2. Python server: API + Telegram bot + serves the built app ---
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HOST=0.0.0.0 PORT=3000 DATA_DIR=/data WEB_DIR=/app/dist
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN pip install -r server/requirements.txt
COPY server ./server
COPY run.py ./
COPY --from=web /web/dist ./dist
VOLUME /data
EXPOSE 3000
CMD ["python", "run.py"]
