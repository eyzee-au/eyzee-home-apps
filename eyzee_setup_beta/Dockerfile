FROM python:3.13-alpine
LABEL io.hass.name="EyZEE Setup (Beta)" io.hass.description="EyZEE Home onboarding — Beta testing" \
      io.hass.version="0.1.0-beta.16-mg24-lab.13-pi.1" io.hass.type="addon" io.hass.arch="aarch64|amd64"
WORKDIR /app
RUN pip install --no-cache-dir PyYAML==6.0.2 ruamel.yaml==0.18.6 websocket-client==1.8.0 cryptography==46.0.3
COPY server.py installer.py subscription.py update_engine.py edition.py beta_test.py index.html reconnect.html /app/
EXPOSE 8099
CMD ["python", "/app/server.py"]
