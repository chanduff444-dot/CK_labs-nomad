/**
 * map-intelligence.js - Phases 1-6 Offline Tactical Navigation & Geographic AI Engine
 * Integrates with SurvivalMap (Leaflet) + FastAPI SQLite store (/api/map/*).
 */
(function () {
  const esc = (s) => String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  const fmtDist = (m) => (m >= 1000 ? `${(m / 1000).toFixed(2)} km` : `${Math.round(m)} m`);
  const fmtDur = (sec) => {
    const s = Math.max(0, Math.round(sec || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    return h > 0 ? `${h}h ${m}m ${r}s` : `${m}m ${r}s`;
  };
  const cardinal = (deg) => {
    if (deg == null || !Number.isFinite(deg)) return "--";
    const dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
    return `${Math.round(((deg % 360) + 360) % 360)}° ${dirs[Math.round((((deg % 360) + 360) % 360) / 45) % 8]}`;
  };

  window.MapIntel = {
    watchId: null,
    tracking: false,
    trackStartMs: 0,
    trackPoints: [],
    trackDistanceM: 0,
    trackMaxSpeedKmh: 0,
    trackPolyline: null,
    trackTimer: null,
    headingUp: false,
    lastGps: {
      lat: null, lon: null, accuracy: null, altitude: null,
      speedKmh: null, heading: null, status: "Standby", updatedAt: null
    },
    hazardLayer: null,
    savedWpLayer: null,
    activeRouteMeta: null,
    currentTab: "nearby",

    init() {
      this._wrapSurvivalMapRoute();
      this.startPassiveGps();
      this.refreshAll();
    },

    _wrapSurvivalMapRoute() {
      if (!window.SurvivalMap || window.SurvivalMap._intelWrapped) return;
      const orig = window.SurvivalMap.plotAndDrawRoute;
      if (typeof orig !== "function") return;
      window.SurvivalMap._intelWrapped = true;
      window.SurvivalMap.plotAndDrawRoute = (startLatLng, endLatLng, destName, destDesc) => {
        const res = orig.call(window.SurvivalMap, startLatLng, endLatLng, destName, destDesc);
        try {
          const distM = window.SurvivalMap.calcDistanceMeters(startLatLng[0], startLatLng[1], endLatLng[0], endLatLng[1]);
          const distKm = Number((distM / 1000).toFixed(2));
          const bearing = window.SurvivalMap.calcBearing ? window.SurvivalMap.calcBearing(startLatLng[0], startLatLng[1], endLatLng[0], endLatLng[1]) : 0;
          this.activeRouteMeta = {
            name: destName || "Destination",
            distance_km: distKm,
            bearing: cardinal(bearing),
            mode: "driving",
            start_lat: startLatLng[0], start_lon: startLatLng[1],
            end_lat: endLatLng[0], end_lon: endLatLng[1]
          };
          fetch("/api/map/routes", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              name: destName || "Route",
              start_lat: startLatLng[0], start_lon: startLatLng[1],
              end_lat: endLatLng[0], end_lon: endLatLng[1],
              distance_km: distKm,
              duration_min: Number(((distKm / 35) * 60).toFixed(1)),
              mode: "driving",
              geometry: [[startLatLng[0], startLatLng[1]], [endLatLng[0], endLatLng[1]]]
            })
          }).then(() => this.loadRoutes()).catch(() => {});
        } catch (_) {}
        return res;
      };
    },

    getOrigin() {
      if (this.lastGps.lat != null && this.lastGps.lon != null) {
        return { lat: this.lastGps.lat, lon: this.lastGps.lon };
      }
      if (window.SurvivalMap && window.SurvivalMap.map) {
        const c = window.SurvivalMap.getUserOrCenterLocation();
        if (c) return { lat: c.lat, lon: c.lng };
      }
      return { lat: 13.19598, lon: 80.1331 };
    },

    // ── Phase 1: Live GPS HUD & Compass ─────────────────────────────
    startPassiveGps() {
      if (!("geolocation" in navigator)) {
        this.lastGps.status = "Unavailable";
        this.renderGpsHud();
        return;
      }
      if (this.watchId != null) return;
      this.watchId = navigator.geolocation.watchPosition(
        (pos) => {
          const c = pos.coords;
          const speedKmh = c.speed != null && Number.isFinite(c.speed) ? Math.max(0, c.speed * 3.6) : 0;
          this.lastGps = {
            lat: c.latitude,
            lon: c.longitude,
            accuracy: c.accuracy != null ? Math.round(c.accuracy) : null,
            altitude: c.altitude != null && Number.isFinite(c.altitude) ? Math.round(c.altitude) : null,
            speedKmh: Number(speedKmh.toFixed(1)),
            heading: c.heading != null && Number.isFinite(c.heading) ? c.heading : this.lastGps.heading,
            status: "Connected",
            updatedAt: new Date().toLocaleTimeString()
          };
          this.renderGpsHud();
          if (this.tracking) this._recordTrackPoint(c.latitude, c.longitude, c.altitude, speedKmh);
        },
        () => {
          if (this.lastGps.status !== "Connected") {
            this.lastGps.status = "Manual / Offline";
            this.renderGpsHud();
          }
        },
        { enableHighAccuracy: true, maximumAge: 5000, timeout: 10000 }
      );
    },

    renderGpsHud() {
      const g = this.lastGps;
      const set = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
      const origin = this.getOrigin();
      const lat = g.lat != null ? g.lat : origin.lat;
      const lon = g.lon != null ? g.lon : origin.lon;
      set("miGpsStatus", g.status);
      set("miGpsLat", `${Math.abs(lat).toFixed(5)}° ${lat >= 0 ? "N" : "S"}`);
      set("miGpsLon", `${Math.abs(lon).toFixed(5)}° ${lon >= 0 ? "E" : "W"}`);
      set("miGpsAcc", g.accuracy != null ? `±${g.accuracy} m` : "--");
      set("miGpsAlt", g.altitude != null ? `${g.altitude} m` : "N/A");
      set("miGpsSpeed", g.speedKmh != null ? `${g.speedKmh} km/h` : "0 km/h");
      set("miGpsHeading", cardinal(g.heading));
      set("miGpsTime", g.updatedAt || "--");
      const dot = document.getElementById("miGpsDot");
      if (dot) dot.style.background = g.status === "Connected" ? "var(--green)" : "var(--amber)";
    },

    copyCoords() {
      const o = this.getOrigin();
      const txt = `${o.lat.toFixed(6)}, ${o.lon.toFixed(6)}`;
      navigator.clipboard?.writeText(txt).then(() => {
        const btn = document.getElementById("miCopyCoordBtn");
        if (btn) { const old = btn.textContent; btn.textContent = "✓ Copied"; setTimeout(() => { btn.textContent = old; }, 1500); }
      }).catch(() => {});
    },

    toggleCompassMode() {
      this.headingUp = !this.headingUp;
      const btn = document.getElementById("miCompassModeBtn");
      if (btn) btn.textContent = this.headingUp ? "🧭 Heading-Up" : "🧭 North-Up";
      const mapEl = document.getElementById("worldMapCv");
      if (mapEl && !this.headingUp) mapEl.style.transform = "";
    },

    // ── Phase 1C: GPS Tracking + GPX Export ─────────────────────────
    toggleTracking() {
      if (this.tracking) {
        this.stopTracking();
      } else {
        this.startTracking();
      }
    },

    startTracking() {
      this.tracking = true;
      this.trackStartMs = Date.now();
      this.trackPoints = [];
      this.trackDistanceM = 0;
      this.trackMaxSpeedKmh = 0;
      const o = this.getOrigin();
      this._recordTrackPoint(o.lat, o.lon, this.lastGps.altitude, this.lastGps.speedKmh || 0);
      const btn = document.getElementById("mapTrackBtn");
      if (btn) { btn.textContent = "⏹ Stop Track"; btn.style.borderColor = "#ef4444"; btn.style.color = "#f87171"; }
      this.trackTimer = setInterval(() => this._updateTrackLiveBadge(), 1000);
      this._updateTrackLiveBadge();
    },

    _recordTrackPoint(lat, lon, alt, speedKmh) {
      if (this.trackPoints.length > 0 && window.SurvivalMap) {
        const prev = this.trackPoints[this.trackPoints.length - 1];
        const seg = window.SurvivalMap.calcDistanceMeters(prev.lat, prev.lon, lat, lon);
        if (seg < 2 && this.trackPoints.length > 1) return; // ignore GPS jitter < 2m
        this.trackDistanceM += seg;
      }
      if (speedKmh > this.trackMaxSpeedKmh) this.trackMaxSpeedKmh = speedKmh;
      this.trackPoints.push({ lat, lon, alt: alt ?? null, speed: speedKmh || 0, time: new Date().toISOString() });
      if (window.SurvivalMap && window.SurvivalMap.map && window.L) {
        if (this.trackPolyline) window.SurvivalMap.map.removeLayer(this.trackPolyline);
        this.trackPolyline = L.polyline(this.trackPoints.map(p => [p.lat, p.lon]), { color: "#22c55e", weight: 4, opacity: 0.9 }).addTo(window.SurvivalMap.map);
      }
      this._updateTrackLiveBadge();
    },

    _updateTrackLiveBadge() {
      const el = document.getElementById("miTrackLive");
      if (!el) return;
      if (!this.tracking) { el.style.display = "none"; return; }
      const dur = (Date.now() - this.trackStartMs) / 1000;
      const avg = dur > 0 ? ((this.trackDistanceM / 1000) / (dur / 3600)) : 0;
      el.style.display = "block";
      el.textContent = `● REC ${fmtDur(dur)} · ${fmtDist(this.trackDistanceM)} · Avg ${avg.toFixed(1)} km/h · Max ${this.trackMaxSpeedKmh.toFixed(1)} km/h (${this.trackPoints.length} pts)`;
    },

    async stopTracking() {
      this.tracking = false;
      clearInterval(this.trackTimer);
      this._updateTrackLiveBadge();
      const btn = document.getElementById("mapTrackBtn");
      if (btn) { btn.textContent = "⏺ Start Track"; btn.style.borderColor = "rgba(34,197,94,0.45)"; btn.style.color = "#4ade80"; }
      if (!this.trackPoints.length) return;
      const dur = (Date.now() - this.trackStartMs) / 1000;
      const avg = dur > 0 ? Number(((this.trackDistanceM / 1000) / (dur / 3600)).toFixed(2)) : 0;
      const name = prompt("Save GPS Track as:", `Field Track ${new Date().toLocaleTimeString()}`) || `Field Track ${new Date().toLocaleTimeString()}`;
      try {
        await fetch("/api/map/tracks", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name,
            points: this.trackPoints,
            duration_sec: Math.round(dur),
            distance_m: Math.round(this.trackDistanceM),
            avg_speed_kmh: avg,
            max_speed_kmh: Number(this.trackMaxSpeedKmh.toFixed(2)),
            started_at: new Date(this.trackStartMs).toISOString()
          })
        });
        this.loadTracks();
        this.switchDrawerTab("tracks");
      } catch (e) {
        alert("Failed to save track: " + e.message);
      }
    },

    async loadTracks() {
      const box = document.getElementById("miTracksList");
      if (!box) return;
      try {
        const d = await (await fetch("/api/map/tracks")).json();
        const items = d.tracks || [];
        if (!items.length) { box.innerHTML = '<div style="font-size:12px;color:var(--text-faint);">No GPS tracks recorded yet. Click "⏺ Start Track" to record your path.</div>'; return; }
        box.innerHTML = items.map(t => `
          <div class="mi-item-card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <strong>🛰️ ${esc(t.name)}</strong>
              <span style="font-size:11px;color:var(--coral);">${fmtDist(t.distance_m)} · ${fmtDur(t.duration_sec)}</span>
            </div>
            <div style="font-size:11px;color:var(--text-faint);margin-top:3px;">Avg ${Number(t.avg_speed_kmh).toFixed(1)} km/h · Max ${Number(t.max_speed_kmh).toFixed(1)} km/h · ${t.point_count} pts · ${esc((t.started_at || "").slice(0, 10))}</div>
            <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap;">
              <button class="action-btn-sm sec" onclick='MapIntel.showTrackOnMap(${JSON.stringify(t.points || [])})'>View</button>
              <a class="action-btn-sm sec" style="text-decoration:none;" href="/api/map/tracks/${esc(t.id)}/gpx" download="track_${esc(t.id)}.gpx">⬇ GPX</a>
              <button class="action-btn-sm sec" onclick="MapIntel.deleteTrack('${esc(t.id)}')">Delete</button>
            </div>
          </div>
        `).join("");
      } catch (_) {}
    },

    showTrackOnMap(points) {
      if (!window.SurvivalMap || !window.SurvivalMap.map || !window.L || !points.length) return;
      if (this.trackPolyline) window.SurvivalMap.map.removeLayer(this.trackPolyline);
      const latlngs = points.map(p => [p.lat, p.lon]);
      this.trackPolyline = L.polyline(latlngs, { color: "#22c55e", weight: 4 }).addTo(window.SurvivalMap.map);
      window.SurvivalMap.map.fitBounds(L.latLngBounds(latlngs), { padding: [40, 40], maxZoom: 15 });
    },

    async deleteTrack(id) {
      await fetch(`/api/map/tracks/${id}`, { method: "DELETE" });
      this.loadTracks();
    },

    // ── Phase 2: Offline Regions Manager ────────────────────────────
    async loadRegions() {
      const box = document.getElementById("miRegionsList");
      const rpCov = document.getElementById("miRpCoverage");
      try {
        const d = await (await fetch("/api/map/regions")).json();
        const items = d.regions || [];
        if (rpCov) rpCov.textContent = items.length ? `${items.length} region(s) saved` : "Preloaded DB active";
        if (!box) return;
        if (!items.length) {
          box.innerHTML = '<div style="font-size:12px;color:var(--text-faint);">No custom offline regions logged yet. Use the form above to download any city/area for 100% offline use.</div>';
          return;
        }
        box.innerHTML = items.map(r => `
          <div class="mi-item-card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>📦 ${esc(r.name)}</strong>
              <span style="font-size:11px;color:var(--green);">${r.radius_km} km · +${r.poi_count} POIs</span>
            </div>
            <div style="font-size:11px;color:var(--text-faint);margin-top:3px;">Center: ${r.lat.toFixed(4)}, ${r.lon.toFixed(4)} · Saved ${esc((r.downloaded_at || "").slice(0, 10))}</div>
            <div style="margin-top:6px;display:flex;gap:6px;">
              <button class="action-btn-sm sec" onclick="SurvivalMap.map && SurvivalMap.map.setView([${r.lat}, ${r.lon}], 13)">Fly To</button>
              <button class="action-btn-sm sec" onclick="MapIntel.deleteRegion('${esc(r.id)}')">Delete</button>
            </div>
          </div>
        `).join("");
      } catch (_) {}
    },

    async downloadCustomRegion() {
      const label = (document.getElementById("miRegionName")?.value || "").trim();
      const radius = Number(document.getElementById("miRegionRadius")?.value || 15);
      const o = this.getOrigin();
      const btn = document.getElementById("miRegionBtn");
      if (btn) { btn.disabled = true; btn.textContent = "⏳ Downloading…"; }
      try {
        const res = await fetch("/api/map/facilities/sync", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ lat: o.lat, lon: o.lon, radius_km: radius, label })
        });
        const d = await res.json();
        if (!res.ok || !d.ok) throw new Error(d.error || "Sync failed");
        alert(`Saved ${d.added} new offline POIs (${d.total} total) for ${radius} km radius!`);
        this.loadRegions();
        this.loadAreaAnalysis();
      } catch (e) {
        alert("Offline region download failed: " + e.message);
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = "⬇ Download Region POIs"; }
      }
    },

    async deleteRegion(id) {
      await fetch(`/api/map/regions/${id}`, { method: "DELETE" });
      this.loadRegions();
    },

    // ── Phase 3: Nearby Resources + Area Analysis + Structured Hazards
    async filterNearby(category = "hospital") {
      const box = document.getElementById("miNearbyList");
      if (!box) return;
      document.querySelectorAll(".mi-cat-chip").forEach(b => b.classList.toggle("active", b.dataset.cat === category));
      const o = this.getOrigin();
      box.innerHTML = '<div style="font-size:12px;color:var(--text-faint);">Searching offline database…</div>';
      try {
        const d = await (await fetch(`/api/map/facilities?lat=${o.lat}&lon=${o.lon}&category=${encodeURIComponent(category)}`)).json();
        const facs = (d.facilities || []).slice(0, 12);
        if (!facs.length) {
          box.innerHTML = `<div style="font-size:12px;color:var(--text-faint);">No offline "${esc(category)}" entries saved yet. Click "⬇ Save Area Offline" while online to cache them.</div>`;
          return;
        }
        box.innerHTML = facs.map(f => {
          const distM = window.SurvivalMap ? window.SurvivalMap.calcDistanceMeters(o.lat, o.lon, f.lat, f.lon) : 0;
          return `
            <div class="mi-item-card" style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
              <div>
                <strong style="font-size:12.5px;">${esc(f.name)}</strong>
                <div style="font-size:11px;color:var(--text-faint);">${esc(f.category)} · ${esc(f.city || "")} · <span style="color:var(--coral);">${fmtDist(distM)}</span></div>
              </div>
              <button class="action-btn-sm sec" onclick="SurvivalMap.routeToPlace(${f.lat}, ${f.lon}, '${esc(f.name).replace(/'/g, "\\'")}')">🛣️ Route</button>
            </div>
          `;
        }).join("");
      } catch (e) {
        box.innerHTML = `<div style="font-size:12px;color:var(--red);">Error: ${esc(e.message)}</div>`;
      }
    },

    async loadAreaAnalysis() {
      const o = this.getOrigin();
      try {
        const d = await (await fetch(`/api/map/analyze?lat=${o.lat}&lon=${o.lon}&radius_km=12`)).json();
        const a = d.analysis;
        if (!a) return;
        const rpNearby = document.getElementById("miRpNearby");
        if (rpNearby) {
          const c = a.offline_coverage.by_category || {};
          rpNearby.innerHTML = `
            <div class="mi-res-grid">
              <div class="mi-res-tile" onclick="MapIntel.switchDrawerTab('nearby');MapIntel.filterNearby('hospital')"><span class="mi-res-count">${c.hospital || 0}</span><span class="mi-res-lbl">🏥 Hosp</span></div>
              <div class="mi-res-tile" onclick="MapIntel.switchDrawerTab('nearby');MapIntel.filterNearby('clinic')"><span class="mi-res-count">${c.clinic || 0}</span><span class="mi-res-lbl">🩺 Clinic</span></div>
              <div class="mi-res-tile" onclick="MapIntel.switchDrawerTab('nearby');MapIntel.filterNearby('pharmacy')"><span class="mi-res-count">${c.pharmacy || 0}</span><span class="mi-res-lbl">💊 Pharm</span></div>
              <div class="mi-res-tile" onclick="MapIntel.switchDrawerTab('nearby');MapIntel.filterNearby('shelter')"><span class="mi-res-count">${c.shelter || 0}</span><span class="mi-res-lbl">🏠 Shelt</span></div>
              <div class="mi-res-tile" onclick="MapIntel.switchDrawerTab('nearby');MapIntel.filterNearby('police')"><span class="mi-res-count">${c.police || 0}</span><span class="mi-res-lbl">🚓 Police</span></div>
              <div class="mi-res-tile" onclick="MapIntel.switchDrawerTab('nearby');MapIntel.filterNearby('grocery')"><span class="mi-res-count">${c.grocery || 0}</span><span class="mi-res-lbl">🛒 Food</span></div>
            </div>
            <div class="mi-meta-pills">
              <div class="mi-meta-pill" style="cursor:pointer;" onclick="MapIntel.switchDrawerTab('hazards')"><span>⚠️ Hazards</span><strong style="color:${a.active_hazards.length ? 'var(--red)' : 'var(--green)'};">${a.active_hazards.length}</strong></div>
              <div class="mi-meta-pill" style="cursor:pointer;" onclick="MapIntel.switchDrawerTab('waypoints')"><span>📍 Saved</span><strong style="color:var(--text-main);">${a.nearby_waypoints.length}</strong></div>
            </div>
          `;
        }
      } catch (_) {}
    },

    async loadHazards() {
      const box = document.getElementById("miHazardsList");
      try {
        const d = await (await fetch("/api/map/hazards")).json();
        const items = d.hazards || [];
        this._drawHazardsOnMap(items);
        if (!box) return;
        if (!items.length) {
          box.innerHTML = '<div style="font-size:12px;color:var(--text-faint);">No hazard zones marked. Add flood, fire, road closure, or landslide zones above.</div>';
          return;
        }
        box.innerHTML = items.map(h => `
          <div class="mi-item-card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>⚠️ ${esc(h.name)}</strong>
              <span style="font-size:10.5px;padding:2px 7px;border-radius:8px;background:${h.severity === 'high' ? 'rgba(239,68,68,0.2)' : 'rgba(245,158,11,0.2)'};color:${h.severity === 'high' ? '#fca5a5' : '#fcd34d'};">${esc(h.severity.toUpperCase())} · ${esc(h.status)}</span>
            </div>
            <div style="font-size:11px;color:var(--text-faint);margin-top:3px;">${esc(h.hazard_type)} · ${Math.round(h.radius_m)}m radius · ${h.lat.toFixed(4)}, ${h.lon.toFixed(4)}</div>
            ${h.notes ? `<div style="font-size:12px;margin-top:4px;color:var(--text-main);">${esc(h.notes)}</div>` : ""}
            <div style="margin-top:6px;display:flex;gap:6px;">
              <button class="action-btn-sm sec" onclick="SurvivalMap.map && SurvivalMap.map.setView([${h.lat}, ${h.lon}], 15)">Fly To</button>
              <button class="action-btn-sm sec" onclick="MapIntel.toggleHazardStatus('${esc(h.id)}', '${h.status === 'active' ? 'resolved' : 'active'}')">${h.status === 'active' ? 'Mark Resolved' : 'Re-activate'}</button>
              <button class="action-btn-sm sec" onclick="MapIntel.deleteHazard('${esc(h.id)}')">Delete</button>
            </div>
          </div>
        `).join("");
      } catch (_) {}
    },

    _drawHazardsOnMap(items) {
      if (!window.SurvivalMap || !window.SurvivalMap.map || !window.L) return;
      if (this.hazardLayer) window.SurvivalMap.map.removeLayer(this.hazardLayer);
      this.hazardLayer = L.layerGroup();
      items.filter(h => h.status === "active").forEach(h => {
        const col = h.severity === "high" ? "#ef4444" : h.severity === "moderate" ? "#f59e0b" : "#eab308";
        L.circle([h.lat, h.lon], { radius: h.radius_m || 300, color: col, fillColor: col, fillOpacity: 0.22, weight: 2 })
          .bindPopup(`<strong>⚠️ ${esc(h.name)}</strong><br>Type: ${esc(h.hazard_type)} (${esc(h.severity)})<br>${esc(h.notes || "")}`)
          .addTo(this.hazardLayer);
      });
      this.hazardLayer.addTo(window.SurvivalMap.map);
    },

    async addHazard() {
      const o = this.getOrigin();
      const hazard_type = document.getElementById("miHazType")?.value || "flood";
      const severity = document.getElementById("miHazSev")?.value || "high";
      const radius_m = Number(document.getElementById("miHazRadius")?.value || 300);
      const notes = (document.getElementById("miHazNotes")?.value || "").trim();
      const name = `${hazard_type.replace("_", " ").replace(/\b\w/g, c => c.toUpperCase())} Zone`;
      await fetch("/api/map/hazards", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, hazard_type, severity, radius_m, notes, lat: o.lat, lon: o.lon })
      });
      if (document.getElementById("miHazNotes")) document.getElementById("miHazNotes").value = "";
      this.loadHazards();
      this.loadAreaAnalysis();
    },

    async toggleHazardStatus(id, status) {
      await fetch(`/api/map/hazards/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status })
      });
      this.loadHazards();
      this.loadAreaAnalysis();
    },

    async deleteHazard(id) {
      await fetch(`/api/map/hazards/${id}`, { method: "DELETE" });
      this.loadHazards();
      this.loadAreaAnalysis();
    },

    // ── Phase 4: Waypoint Manager, Field Notebook, Route History ────
    async loadWaypoints() {
      const box = document.getElementById("miWaypointsList");
      const q = (document.getElementById("miWpSearch")?.value || "").trim();
      try {
        const d = await (await fetch(`/api/map/waypoints?q=${encodeURIComponent(q)}`)).json();
        const items = d.waypoints || [];
        this._drawWaypointsOnMap(items);
        if (!box) return;
        if (!items.length) {
          box.innerHTML = '<div style="font-size:12px;color:var(--text-faint);">No SQLite waypoints saved yet. Add your Home, Shelter, Water, or Meeting Point above.</div>';
          return;
        }
        box.innerHTML = items.map(w => `
          <div class="mi-item-card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>📍 ${esc(w.name)}</strong>
              <span style="font-size:10.5px;color:var(--coral);text-transform:uppercase;">${esc(w.category)}</span>
            </div>
            <div style="font-size:11px;color:var(--text-faint);margin-top:2px;">${w.lat.toFixed(5)}, ${w.lon.toFixed(5)}${w.notes ? " · " + esc(w.notes) : ""}</div>
            <div style="margin-top:6px;display:flex;gap:6px;">
              <button class="action-btn-sm sec" onclick="SurvivalMap.map && SurvivalMap.map.setView([${w.lat}, ${w.lon}], 15)">Fly To</button>
              <button class="action-btn-sm sec" onclick="SurvivalMap.routeToPlace(${w.lat}, ${w.lon}, '${esc(w.name).replace(/'/g, "\\'")}')">🛣️ Route</button>
              <button class="action-btn-sm sec" onclick="MapIntel.deleteWaypoint('${esc(w.id)}')">Delete</button>
            </div>
          </div>
        `).join("");
      } catch (_) {}
    },

    _drawWaypointsOnMap(items) {
      if (!window.SurvivalMap || !window.SurvivalMap.map || !window.L) return;
      if (this.savedWpLayer) window.SurvivalMap.map.removeLayer(this.savedWpLayer);
      this.savedWpLayer = L.layerGroup();
      items.forEach(w => {
        L.circleMarker([w.lat, w.lon], { radius: 7, color: "#d97757", fillColor: "#f97316", fillOpacity: 0.9, weight: 2 })
          .bindPopup(`<strong>📍 ${esc(w.name)}</strong><br>${esc(w.category)}<br>${esc(w.notes || "")}`)
          .addTo(this.savedWpLayer);
      });
      this.savedWpLayer.addTo(window.SurvivalMap.map);
    },

    async addWaypoint() {
      const o = this.getOrigin();
      const name = (document.getElementById("miWpName")?.value || "").trim();
      const category = document.getElementById("miWpCat")?.value || "custom";
      const notes = (document.getElementById("miWpNotes")?.value || "").trim();
      if (!name) { alert("Enter a waypoint name."); return; }
      await fetch("/api/map/waypoints", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, category, notes, lat: o.lat, lon: o.lon })
      });
      document.getElementById("miWpName").value = "";
      if (document.getElementById("miWpNotes")) document.getElementById("miWpNotes").value = "";
      this.loadWaypoints();
      this.loadAreaAnalysis();
    },

    async deleteWaypoint(id) {
      await fetch(`/api/map/waypoints/${id}`, { method: "DELETE" });
      this.loadWaypoints();
      this.loadAreaAnalysis();
    },

    async loadNotes() {
      const box = document.getElementById("miNotesList");
      if (!box) return;
      try {
        const d = await (await fetch("/api/map/notes")).json();
        const items = d.notes || [];
        if (!items.length) {
          box.innerHTML = '<div style="font-size:12px;color:var(--text-faint);">No field notebook observations yet.</div>';
          return;
        }
        box.innerHTML = items.map(n => `
          <div class="mi-item-card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>📓 ${esc(n.location_name)}</strong>
              <span style="font-size:10.5px;color:var(--text-faint);">${esc((n.created_at || "").slice(0, 10))}</span>
            </div>
            <div style="font-size:12px;color:var(--text-main);margin-top:4px;">${esc(n.observation)}</div>
            <div style="font-size:10.5px;color:var(--text-faint);margin-top:3px;">${n.lat.toFixed(5)}, ${n.lon.toFixed(5)}</div>
            <div style="margin-top:6px;display:flex;gap:6px;">
              <button class="action-btn-sm sec" onclick="SurvivalMap.map && SurvivalMap.map.setView([${n.lat}, ${n.lon}], 15)">Fly To</button>
              <button class="action-btn-sm sec" onclick="MapIntel.deleteNote('${esc(n.id)}')">Delete</button>
            </div>
          </div>
        `).join("");
      } catch (_) {}
    },

    async addNote() {
      const o = this.getOrigin();
      const location_name = (document.getElementById("miNoteLoc")?.value || "").trim() || `Point ${o.lat.toFixed(4)}, ${o.lon.toFixed(4)}`;
      const observation = (document.getElementById("miNoteObs")?.value || "").trim();
      if (!observation) { alert("Enter your field observation."); return; }
      await fetch("/api/map/notes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ location_name, observation, lat: o.lat, lon: o.lon })
      });
      document.getElementById("miNoteLoc").value = "";
      document.getElementById("miNoteObs").value = "";
      this.loadNotes();
    },

    async deleteNote(id) {
      await fetch(`/api/map/notes/${id}`, { method: "DELETE" });
      this.loadNotes();
    },

    async loadRoutes() {
      const box = document.getElementById("miRoutesList");
      if (!box) return;
      try {
        const d = await (await fetch("/api/map/routes")).json();
        const items = d.routes || [];
        if (!items.length) {
          box.innerHTML = '<div style="font-size:12px;color:var(--text-faint);">No routes logged yet. Plot any route on the map to save history & export GPX.</div>';
          return;
        }
        box.innerHTML = items.map(r => `
          <div class="mi-item-card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>🛣️ ${esc(r.name)}</strong>
              <span style="font-size:11px;color:var(--coral);">${Number(r.distance_km).toFixed(2)} km</span>
            </div>
            <div style="font-size:11px;color:var(--text-faint);margin-top:3px;">${esc((r.created_at || "").slice(0, 16).replace("T", " "))} · ${esc(r.mode)}</div>
            <div style="margin-top:6px;display:flex;gap:6px;">
              <button class="action-btn-sm sec" onclick="SurvivalMap.plotAndDrawRoute([${r.start_lat},${r.start_lon}],[${r.end_lat},${r.end_lon}],'${esc(r.name).replace(/'/g, "\\'")}','Saved Route')">Replay</button>
              <a class="action-btn-sm sec" style="text-decoration:none;" href="/api/map/routes/${esc(r.id)}/gpx" download="route_${esc(r.id)}.gpx">⬇ GPX</a>
              <button class="action-btn-sm sec" onclick="MapIntel.deleteRoute('${esc(r.id)}')">Delete</button>
            </div>
          </div>
        `).join("");
      } catch (_) {}
    },

    async deleteRoute(id) {
      await fetch(`/api/map/routes/${id}`, { method: "DELETE" });
      this.loadRoutes();
    },

    // ── Phase 5: Grounded AI Map Context ────────────────────────────
    getChatMapContext(fromMap = false) {
      const o = this.getOrigin();
      const flagged = Boolean(fromMap || this._nextChatFromMap);
      this._nextChatFromMap = false;
      return {
        lat: o.lat,
        lon: o.lon,
        accuracy: this.lastGps.accuracy,
        active_route: this.activeRouteMeta,
        from_map: flagged
      };
    },

    askAiAreaBrief(customInputId) {
      const o = this.getOrigin();
      const customEl = customInputId ? document.getElementById(customInputId) : null;
      const customQ = customEl ? customEl.value.trim() : "";
      const inp = document.getElementById("promptInput");
      if (!inp) return;
      if (customQ) {
        inp.value = `${customQ} (Map location: ${o.lat.toFixed(5)}, ${o.lon.toFixed(5)})`;
        customEl.value = "";
      } else {
        inp.value = `Analyze this area around ${o.lat.toFixed(5)}, ${o.lon.toFixed(5)}: list verified nearby hospitals, shelters, pharmacies, active hazards, saved waypoints, and my field notes.`;
      }
      this._nextChatFromMap = true;
      if (typeof window.setMode === "function") window.setMode("chat");
      if (typeof window.handleSend === "function") window.handleSend();
    },

    switchDrawerTab(tab) {
      this.currentTab = tab;
      document.querySelectorAll(".mi-tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
      document.querySelectorAll(".mi-tab-pane").forEach(p => { p.style.display = (p.id === `miPane_${tab}`) ? "flex" : "none"; });
      if (tab === "nearby") this.filterNearby("hospital");
      if (tab === "hazards") this.loadHazards();
      if (tab === "waypoints") this.loadWaypoints();
      if (tab === "notes") this.loadNotes();
      if (tab === "tracks") this.loadTracks();
      if (tab === "routes") this.loadRoutes();
      if (tab === "offline") this.loadRegions();
    },

    refreshAll() {
      this.renderGpsHud();
      this.loadAreaAnalysis();
      this.loadHazards();
      this.loadWaypoints();
      this.loadRegions();
      this.filterNearby("hospital");
    }
  };
})();
