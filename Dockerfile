FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DAWNSHEET_IN_DOCKER=1 DAWNSHEET_CONFIG=/data/config.json
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY LICENSE LICENSE.kobo-morning-paper mix.json ./
COPY backpage backpage
COPY fonts fonts
COPY scripts scripts
COPY docker docker
RUN chmod +x docker/*.sh && ln -s /app/docker/paper.sh /usr/local/bin/paper
VOLUME /data
EXPOSE 8090
HEALTHCHECK --interval=5m --start-period=30s CMD ["python", "docker/healthy.py"]
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["python", "scripts/run.py"]
