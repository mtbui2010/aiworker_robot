# real_pair_old_body.sh: sourced by run_real.sh only when robot_body has no mk/sh/real_pair.sh (an older checkout): the
# same functions, so the real robot starts and stops as before. Delete it once every robot_body in use has that file.

# run a step and print how long it took
timed() {
    local label=$1 began rc=0
    shift
    began=$(date +%s.%N)
    "$@" || rc=$?
    awk -v a="$began" -v b="$(date +%s.%N)" -v l="$label" 'BEGIN { printf "[time] %s: %.1f s\n", l, b - a }'
    return $rc
}

stop_api() { stop_one "$API_PIDFILE" API; }

pair_start() {
    timed "$SERVICE_SHORT" start_service || return 1
    or_stop "$SERVICE_PIDFILE" "$SERVICE_NAME" timed API start_api   # no half-started pair: the service stops too
}

pair_stop() {
    alive "$SERVICE_PIDFILE" || alive "$API_PIDFILE" || echo "not running"
    timed "stop API" stop_api                            # the API first: it talks to the service
    timed "stop $SERVICE_SHORT" stop_one "$SERVICE_PIDFILE" "$SERVICE_NAME"
}

pair_status() {
    local rc=0
    SHOW_BODY=1 status_one "$SERVICE_NAME" "$SERVICE_PORT" "$SERVICE_PIDFILE" "$SERVICE_URL/health" || rc=1
    # the safety state (armed, e-stop, stale, link) is a read-only answer of the service
    ! alive "$SERVICE_PIDFILE" || { printf 'safety: '; curl -s -m 3 "$SERVICE_URL$SERVICE_SAFETY_PATH" || printf 'no answer'; echo; }
    status_one API "$PORT" "$API_PIDFILE" "http://$PROBE_HOST:$PORT/skills" || rc=1
    return $rc
}

pair_logs() { show_logs "$SERVICE_LOG" "$API_LOG"; }
