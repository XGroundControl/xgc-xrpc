FROM rust:1.85.1-slim-bookworm@sha256:9f841bbe9e7d8e37ceb96ed907265a3a0df7f44e3737d0b100e7907a679acb36 AS rust
FROM node:20.19.6-bookworm-slim@sha256:b342de02eb4a57cd6986290a69833d20818508db8078dba0197a024193410aee AS node
FROM golang:1.24.13-bookworm@sha256:1a6d4452c65dea36aac2e2d606b01b4a029ec90cc1ae53890540ce6173ea77ac
ENV GOTOOLCHAIN=local PATH="/opt/rust/bin:${PATH}"
COPY --from=rust /usr/local/rustup/toolchains/1.85.1-x86_64-unknown-linux-gnu/ /opt/rust/
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm/ /usr/local/lib/node_modules/npm/
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && test "$(go env GOVERSION)" = go1.24.13 \
 && test "$(rustc --version | cut -d' ' -f2)" = 1.85.1 \
 && test "$(node --version)" = v20.19.6 && npm --version
WORKDIR /work
