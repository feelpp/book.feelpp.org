FROM node:22-bookworm

ENV PATH="/antora/node_modules/.bin:$PATH"
RUN useradd -r -u 999 -d /home/buildkite-agent  buildkite-agent
RUN mkdir /antora && chown -R buildkite-agent /antora &&  mkdir /home/buildkite-agent && chown -R buildkite-agent /home/buildkite-agent
USER buildkite-agent
WORKDIR /antora

COPY --chown=buildkite-agent package.json package-lock.json ./
RUN npm ci
COPY --chown=buildkite-agent . .
