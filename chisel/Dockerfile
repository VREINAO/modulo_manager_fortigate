FROM jpillora/chisel:latest AS chisel_bin
FROM alpine:3.20

RUN apk add --no-cache ca-certificates jq

COPY --from=chisel_bin /ko-app/chisel /usr/local/bin/chisel
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
