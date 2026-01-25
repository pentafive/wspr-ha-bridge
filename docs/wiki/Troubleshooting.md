# Troubleshooting Guide

Common issues and solutions for wspr-ha-bridge.

## HACS Integration Issues

### Sensors Not Appearing

**Symptoms:**
- Integration added successfully but no sensors visible
- Devices page shows entity count but Developer Tools shows nothing

**Solutions:**

1. **Restart Home Assistant:**
   After adding the integration, a full restart (not just reload) may be needed.

2. **Check for errors:**
   Settings > System > Logs, filter by "wspr"

3. **Verify WSPR.live connectivity:**
   ```bash
   curl "http://db1.wspr.live/?query=SELECT%20count()%20FROM%20rx%20LIMIT%201%20FORMAT%20JSON"
   ```

4. **Check callsign activity:**
   Your callsign may not have recent WSPR activity. Check [WSPR.live](https://wspr.live) directly.

### Options Flow Error (500)

**Symptoms:**
- Clicking "Configure" on integration shows error
- Log shows "NameError" or import issues

**Solutions:**

1. **Update to latest version:**
   HACS > Updates > wspr-ha-bridge

2. **Clear browser cache:**
   Hard refresh (Ctrl+Shift+R) on the integrations page

3. **Check logs:**
   ```
   Settings > System > Logs
   Filter: wspr
   ```

### Configuration Not Saving

**Symptoms:**
- Options appear to save but revert

**Solutions:**

1. **Reload the integration:**
   Settings > Devices & Services > WSPR > Reload

2. **Remove and re-add:**
   Delete the integration and add again with correct settings

---

## Connection Issues

### No Data from WSPR.live

**Symptoms:**
- Log shows "Failed to fetch from WSPR.live"
- No spots appearing
- Timeout errors

**Solutions:**

1. **Check WSPR.live availability:**
   ```bash
   curl "http://db1.wspr.live/?query=SELECT%20count()%20FROM%20rx%20LIMIT%201%20FORMAT%20JSON"
   ```
   Expected: JSON response with count

2. **Check your callsign has activity:**
   ```bash
   curl "http://db1.wspr.live/?query=SELECT%20count()%20FROM%20rx%20WHERE%20tx_sign='W1ABC'%20AND%20time%20%3E%20now()%20-%20INTERVAL%2024%20HOUR%20FORMAT%20JSON"
   ```
   If count is 0, your station hasn't been heard recently.

3. **Verify network connectivity:**
   Home Assistant must be able to reach `db1.wspr.live` on port 80.

4. **Check for rate limiting:**
   WSPR.live allows 20 requests/minute. The bridge uses ~0.4/min, so this shouldn't trigger.

### MQTT Connection Failed (Docker Mode)

**Symptoms:**
- "Connection refused" errors
- "Authentication failed" messages
- Sensors not appearing in Home Assistant

**Solutions:**

1. **Verify broker is accessible:**
   ```bash
   mosquitto_pub -h YOUR_BROKER -p 1883 -u USER -P PASS -t test -m "hello"
   ```

2. **Check credentials:**
   - Ensure `HA_MQTT_USER` and `HA_MQTT_PASS` match your broker config
   - Try without authentication if broker allows anonymous

3. **Check port:**
   - Default: 1883 (unencrypted)
   - TLS: 8883 (if configured)

4. **Container networking:**
   ```bash
   # If broker is on host
   docker run --network host ...
   # Or use host.docker.internal
   HA_MQTT_BROKER=host.docker.internal
   ```

---

## No Spots Appearing

### Check Your Activity

WSPR spots only appear if your station is actively transmitting or receiving.

**RX mode:** You must be transmitting WSPR for others to hear you.
- Verify WSJT-X is in WSPR mode and transmitting
- Check your power output
- Confirm antenna is connected

**TX mode:** You must be receiving WSPR and uploading to WSPRnet.
- Verify WSJT-X is decoding and uploading spots
- Check audio levels from receiver
- Confirm internet upload is enabled

### Callsign Format

Ensure your callsign matches exactly what you use on air:
- Case insensitive (W1ABC = w1abc)
- Include portable indicators if used (/P, /M)
- Check for typos

### Time Window

The bridge queries the last 5 minutes by default. New spots take 2-3 minutes to appear in WSPR.live after transmission.

### Filtering Too Strict

Check your options:
- Distance filters may exclude close stations
- Band filter may be limiting results
- Callsign allow/block lists may be misconfigured

---

## Sensor Issues

### Sensors Show "Unknown" or "Unavailable"

**Causes:**
- No data received yet (normal on first start)
- WSPR.live connectivity issue
- Callsign has no recent activity

**Solutions:**

1. **Wait for data:**
   First fetch takes up to 150 seconds (poll interval)

2. **Check feed status:**
   Look at `sensor.wspr_{callsign}_feed_status` for details

3. **Verify callsign activity:**
   Check WSPR.live directly for your callsign

### Global Stats or Weather Sensors Missing

**Causes:**
- Feature disabled in options
- WSPR.live weather tables unavailable

**Solutions:**

1. **Check options:**
   Settings > Devices & Services > WSPR > Configure
   - Enable Global Network Statistics: On
   - Enable Space Weather Data: On

2. **Check logs:**
   Weather data queries may fail silently - check logs for warnings

### Per-Band Sensors Show Zero

**Normal behavior:** Bands with no activity show 0 spots.

**If unexpected:**
- Check that spots exist on that band for your callsign
- Verify band isn't filtered in options

---

## Performance Issues

### High CPU Usage

1. **Increase poll interval:**
   Options > Poll Interval: 300 (5 minutes instead of 2.5)

2. **Disable unused features:**
   - Turn off global stats if not needed
   - Turn off weather if not needed

### Slow Dashboard

1. **Reduce history graphs:**
   Use 12h instead of 24h for graphs

2. **Limit sensors displayed:**
   Don't show all 95+ sensors on one view

---

## Debug Mode

### Enabling Debug Logging

Add to `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.wspr: debug
```

Restart Home Assistant and check logs.

### Docker Debug Mode

```yaml
# docker-compose.yaml or .env
DEBUG_MODE: "true"
```

Debug output includes:
- Query details
- Spot processing steps
- MQTT publish confirmations
- Deduplication decisions

---

## Common Log Messages

| Message | Meaning | Action |
|---------|---------|--------|
| `Fetched X spots` | Normal operation | None |
| `WSPR.live timeout` | Network issue | Check connectivity |
| `Duplicate spot` | Dedup working | None, expected |
| `Failed to fetch` | Query failed | Check WSPR.live status |
| `Failed to fetch global stats` | Weather query failed | Check WSPR.live |

---

## Getting Help

1. **Check existing issues:**
   [GitHub Issues](https://github.com/pentafive/wspr-ha-bridge/issues)

2. **Provide details when reporting:**
   - Bridge version (from manifest.json)
   - Home Assistant version
   - Relevant log excerpts
   - Configuration (redact credentials)
   - Steps to reproduce

3. **WSPR.live status:**
   Check [wspr.live](https://wspr.live) for server status

4. **Community:**
   - WSPR groups on groups.io
   - Amateur radio subreddits
   - Home Assistant forums
