FROM python:3.12-slim
WORKDIR /app
COPY server.py accounts.py speech.py /app/
COPY web /app/web
RUN mkdir /data && touch /data/.keep && chown -R 10001:10001 /data
USER 10001:10001
ENV PYTHONUNBUFFERED=1 VOICELINK_DATA=/data
EXPOSE 8788
ENTRYPOINT ["python","/app/server.py"]
