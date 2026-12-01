/**
 * survival-map.js - Chandu AI Lab Tactical Google Earth, Routing & Navigation Engine
 * ZERO API KEYS REQUIRED. ZERO WATERMARKS. 100% OFFLINE CAPABLE.
 * Features:
 * - Real Google Earth Hybrid Satellite imagery (up to zoom 21)
 * - 100% Offline Vector Basemap fallback from local static/world-data.js
 * - Emergency Hospital & Shelter Locator (finds closest facility instantly)
 * - Turn-by-Turn Offline/Online Route Navigator with polyline drawing
 * - Distance, Walking time, Vehicle time, and Compass Heading calculation
 * - AI Evacuation Briefing integration (sends route directly to LLM)
 */
(function (global) {
  "use strict";

  const SurvivalMap = {
    map: null,
    currentLayer: "google_hybrid",
    layers: {},
    markers: [],
    perimeters: [],
    measureMode: false,
    measurePoints: [],
    measureLine: null,
    routingMode: false,
    activeRouteLayer: null,
    userMarker: null,
    nearbyLayer: null,
    compassEnabled: false,
    compassHandler: null,
    isMounted: false,

    // Offline Strategic Global Cities
    OFFLINE_CITIES: [
      { name: "Chennai", lat: 13.0827, lon: 80.2707, country: "India", type: "Major Metro & Port" },
      { name: "New Delhi", lat: 28.6139, lon: 77.2090, country: "India", type: "Capital" },
      { name: "Mumbai", lat: 19.0760, lon: 72.8777, country: "India", type: "Port & Commercial Hub" },
      { name: "Bengaluru", lat: 12.9716, lon: 77.5946, country: "India", type: "Tech Hub" },
      { name: "Kolkata", lat: 22.5726, lon: 88.3639, country: "India", type: "Port" },
      { name: "Hyderabad", lat: 17.3850, lon: 78.4867, country: "India", type: "Major Hub" },
      { name: "London", lat: 51.5074, lon: -0.1278, country: "UK", type: "Capital" },
      { name: "New York", lat: 40.7128, lon: -74.0060, country: "USA", type: "Major Hub & Port" },
      { name: "Washington DC", lat: 38.9072, lon: -77.0369, country: "USA", type: "Capital" },
      { name: "Tokyo", lat: 35.6762, lon: 139.6503, country: "Japan", type: "Capital" },
      { name: "Paris", lat: 48.8566, lon: 2.3522, country: "France", type: "Capital" },
      { name: "Berlin", lat: 52.5200, lon: 13.4050, country: "Germany", type: "Capital" },
      { name: "Sydney", lat: -33.8688, lon: 151.2093, country: "Australia", type: "Port" },
      { name: "Singapore", lat: 1.3521, lon: 103.8198, country: "Singapore", type: "Maritime Chokepoint" },
      { name: "Dubai", lat: 25.2048, lon: 55.2708, country: "UAE", type: "Aviation & Logistics" },
      { name: "Cairo", lat: 30.0444, lon: 31.2357, country: "Egypt", type: "Suez Gateway" }
    ],

    init: function (containerId) {
      const container = document.getElementById(containerId);
      if (!container || !window.L) return;

      if (this.map) {
        this.map.invalidateSize();
        return;
      }

      // Default center: coordinates 12.82097, 80.14084 (as seen in user screenshot)
      const defaultCenter = [12.82097, 80.14084];
      const defaultZoom = 13;

      this.map = L.map(containerId, {
        center: defaultCenter,
        zoom: defaultZoom,
        minZoom: 2,
        maxZoom: 21,
        zoomControl: false,
        attributionControl: false,
        worldCopyJump: true
      });

      L.control.zoom({ position: "topright" }).addTo(this.map);

      // 1. Build Offline Vector Basemap
      const offlineGroup = L.layerGroup();
      if (window.WORLD_GEOJSON) {
        L.geoJSON(window.WORLD_GEOJSON, {
          style: function () {
            return { fillColor: "#21201d", fillOpacity: 0.95, color: "#3a3731", weight: 1.2 };
          },
          onEachFeature: (feature, layer) => {
            const name = feature.properties?.name || "Region";
            layer.bindTooltip(`<strong>${name}</strong>`, { sticky: true });
          }
        }).addTo(offlineGroup);
      }

      // 2. High-Definition Free Layers (ZERO API KEYS)
      this.layers = {
        google_hybrid: L.tileLayer("https://mt{s}.google.com/vt/lyrs=y&x={x}&y={y}&z={z}", {
          subdomains: ["0", "1", "2", "3"],
          maxZoom: 21,
          maxNativeZoom: 20
        }),
        google_sat: L.tileLayer("https://mt{s}.google.com/vt/lyrs=s&x={x}&y={y}&z={z}", {
          subdomains: ["0", "1", "2", "3"],
          maxZoom: 21,
          maxNativeZoom: 20
        }),
        google_terrain: L.tileLayer("https://mt{s}.google.com/vt/lyrs=p&x={x}&y={y}&z={z}", {
          subdomains: ["0", "1", "2", "3"],
          maxZoom: 18
        }),
        google_streets: L.tileLayer("https://mt{s}.google.com/vt/lyrs=m&x={x}&y={y}&z={z}", {
          subdomains: ["0", "1", "2", "3"],
          maxZoom: 21
        }),
        offline: offlineGroup
      };

      this.currentLayer = "google_hybrid";
      this.layers[this.currentLayer].addTo(this.map);

      // Mousemove coordinates
      const hudCoords = document.getElementById("mapHudCoords");
      this.map.on("mousemove", (e) => {
        if (hudCoords) {
          const lat = e.latlng.lat.toFixed(5);
          const lng = e.latlng.lng.toFixed(5);
          const latDir = lat >= 0 ? "N" : "S";
          const lngDir = lng >= 0 ? "E" : "W";
          hudCoords.innerHTML = `<span>LAT:</span> <strong>${Math.abs(lat)}° ${latDir}</strong> &nbsp;|&nbsp; <span>LON:</span> <strong>${Math.abs(lng)}° ${lngDir}</strong> &nbsp;|&nbsp; <span>ZOOM:</span> <strong>${this.map.getZoom()}</strong>`;
        }
      });

      // Map Click Handler (Distance measure / Route to clicked point)
      this.map.on("click", (e) => {
        if (this.measureMode) {
          this.handleMeasureClick(e.latlng);
        } else if (this.routingMode) {
          this.handleRoutingClick(e.latlng);
        }
      });

      this.loadWaypoints();
      this.locateUser(false);
      this.isMounted = true;
    },

    setLayer: function (layerKey) {
      if (!this.map || !this.layers[layerKey]) return;
      if (this.currentLayer && this.layers[this.currentLayer]) {
        this.map.removeLayer(this.layers[this.currentLayer]);
      }
      this.layers[layerKey].addTo(this.map);
      this.currentLayer = layerKey;

      const offBadge = document.getElementById("mapOfflineNotice");
      if (offBadge) {
        offBadge.style.display = (layerKey === "offline") ? "flex" : "none";
      }

      document.querySelectorAll(".map-layer-btn").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.layer === layerKey);
      });
    },

    locateUser: function (panTo = true) {
      if (!navigator.geolocation || !this.map) return;
      const statusEl = document.getElementById("mapStatusText");
      if (statusEl) statusEl.textContent = "Acquiring GPS fix...";

      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const lat = pos.coords.latitude;
          const lon = pos.coords.longitude;
          const acc = Math.round(pos.coords.accuracy || 10);

          if (this.userMarker) {
            this.map.removeLayer(this.userMarker);
          }

          const icon = L.divIcon({
            className: "gps-pulse-icon",
            html: `<div class="gps-dot"><div class="gps-ring"></div></div>`,
            iconSize: [20, 20],
            iconAnchor: [10, 10]
          });

          this.userMarker = L.marker([lat, lon], { icon: icon }).addTo(this.map);
          this.userMarker.bindPopup(`
            <div style="font-size:12px; color:#181716;">
              <strong style="color:#d97757;">🎯 Your Position</strong><br>
              Lat: ${lat.toFixed(5)}, Lon: ${lon.toFixed(5)}<br>
              Accuracy: ±${acc}m<br>
              <div style="margin-top:6px;">
                <button onclick="SurvivalMap.routeToNearest('hospital')" style="padding:4px 8px; font-size:11px; background:#ef4444; color:#fff; border:none; border-radius:4px; cursor:pointer;">Route to Nearest Hospital</button>
              </div>
            </div>
          `);

          if (panTo) {
            this.map.setView([lat, lon], 15);
            this.userMarker.openPopup();
          }

          if (statusEl) statusEl.textContent = `GPS Locked (±${acc}m)`;
        },
        () => {
          if (statusEl) statusEl.textContent = "GPS Offline (Manual Mode)";
        },
        { enableHighAccuracy: true, timeout: 6000 }
      );
    },

    enableCompass: async function () {
      const button = document.getElementById("mapCompassEnable");
      const label = document.getElementById("mapCompassHeading");
      if (!("DeviceOrientationEvent" in window)) {
        if (label) label.textContent = "N · SENSOR N/A";
        if (button) button.textContent = "Sensor unavailable";
        return;
      }
      try {
        if (typeof DeviceOrientationEvent.requestPermission === "function") {
          const permission = await DeviceOrientationEvent.requestPermission();
          if (permission !== "granted") throw new Error("permission denied");
        }
        if (this.compassEnabled) return;
        this.compassEnabled = true;
        this.compassHandler = (event) => {
          let heading = Number.isFinite(event.webkitCompassHeading)
            ? event.webkitCompassHeading
            : (Number.isFinite(event.alpha) ? (360 - event.alpha) % 360 : null);
          if (heading === null) return;
          heading = (heading + 360) % 360;
          const rounded = Math.round(heading);
          if (label) label.textContent = `HDG · ${String(rounded).padStart(3, "0")}°`;
          const needle = document.getElementById("mapCompassNeedle");
          if (needle) needle.style.transform = `rotate(${-heading}deg)`;
          if (button) button.textContent = "Live heading on";
        };
        window.addEventListener("deviceorientationabsolute", this.compassHandler, true);
        window.addEventListener("deviceorientation", this.compassHandler, true);
        if (button) button.textContent = "Waiting for sensor…";
        if (label) label.textContent = "N · WAITING";
        window.setTimeout(() => {
          if (this.compassEnabled && label?.textContent === "N · WAITING") {
            label.textContent = "N · NO SIGNAL";
            if (button) button.textContent = "No heading sensor";
          }
        }, 5000);
      } catch (_) {
        if (label) label.textContent = "N · PERMISSION";
        if (button) button.textContent = "Allow motion access";
      }
    },

    // ─────────────────────────────────────────────────────────────
    // ROUTE NAVIGATION ENGINE (Turn-by-Turn + Polyline on Map)
    // ─────────────────────────────────────────────────────────────

    async routeToNearest(facilityType = "hospital") {
      if (!this.map) return;
      const results = await this.findNearby(facilityType, { fitBounds: false });
      if (!results.length) return;
      const origin = this.getUserOrCenterLocation();
      const nearest = results.sort((a, b) => this.calcDistanceMeters(origin.lat, origin.lng, a.lat, a.lon) - this.calcDistanceMeters(origin.lat, origin.lng, b.lat, b.lon))[0];
      this.plotAndDrawRoute([origin.lat, origin.lng], [nearest.lat, nearest.lon], nearest.name, `Offline/OSM ${nearest.category || "place"}`);
    },

    async syncOfflineArea(radiusKm = 15) {
      const btn = document.getElementById("mapSyncOfflineBtn");
      const status = document.getElementById("mapStatusText");
      const origin = this.getUserOrCenterLocation();
      if (!origin) return;
      if (this.map && !this.userMarker && this.map.getZoom() < 7) {
        alert("First click '🎯 GPS' or search your city/coordinates so the map is centered on your area, then click '⬇ Save Area Offline'.");
        return;
      }
      const origLabel = btn ? btn.textContent : "";
      if (btn) { btn.disabled = true; btn.textContent = "⏳ Downloading POIs…"; }
      if (status) status.textContent = `Downloading real POIs within ${radiusKm} km of ${origin.lat.toFixed(4)}, ${origin.lng.toFixed(4)}…`;
      try {
        const res = await fetch("/api/map/facilities/sync", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ lat: origin.lat, lon: origin.lng, radius_km: radiusKm })
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          throw new Error(data.error || `HTTP ${res.status}`);
        }
        const summary = Object.entries(data.categories || {}).map(([k, v]) => `${k}: ${v}`).join(", ");
        if (status) status.textContent = `Offline Pack Saved · +${data.added} local POIs (${data.total} total offline)`;
        alert(`Offline Area Pack Saved!\n\nAdded ${data.added} new places within ${data.radius_km} km (Total offline database: ${data.total}).\n${summary ? "Breakdown: " + summary : ""}\n\nThese are now stored permanently in emergency_facilities.json for 100% offline Map & Chat use.`);
        // Refresh nearby hospitals on screen immediately
        await this.findNearby("hospital");
      } catch (err) {
        if (status) status.textContent = `Offline sync failed: ${err.message}`;
        alert("Could not download area POIs: " + err.message);
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = origLabel || "⬇ Save Area Offline"; }
      }
    },

    async findNearby(query, opts = {}) {
      const shouldFit = opts.fitBounds !== false;
      const text = String(query || "").toLowerCase();
      const status = document.getElementById("mapStatusText");
      const center = this.map ? this.getUserOrCenterLocation() : null;

      // Helper: query local offline emergency facilities database (does NOT touch map zoom!)
      const fetchLocalFacilities = async () => {
        try {
          const qs = center
            ? `lat=${center.lat}&lon=${center.lng}&category=${encodeURIComponent(text)}`
            : `category=${encodeURIComponent(text)}`;
          const localResp = await fetch(`/api/map/facilities?${qs}`);
          if (localResp.ok) {
            const localData = await localResp.json();
            if (localData.facilities && localData.facilities.length) {
              return localData.facilities.map(f => ({
                id: `local/${f.name}`,
                name: f.name + (f.city ? ` (${f.city})` : ""),
                category: f.category,
                lat: f.lat,
                lon: f.lon
              }));
            }
          }
        } catch (_) {}
        return [];
      };

      // If map is not initialized yet, return local offline facilities directly
      if (!this.map) {
        return await fetchLocalFacilities();
      }

      const groups = [
        { words: /clinic|doctor|medical|hospital|pharmacy|health|dentist/, tags: ['node["amenity"~"^(hospital|clinic|doctors|pharmacy|dentist)$"]','way["amenity"~"^(hospital|clinic|doctors|pharmacy|dentist)$"]','relation["amenity"~"^(hospital|clinic|doctors|pharmacy|dentist)$"]'] },
        { words: /shelter|evacuation|relief|refuge/, tags: ['node["amenity"="shelter"]','way["amenity"="shelter"]','node["social_facility"="shelter"]','way["social_facility"="shelter"]'] },
        { words: /police|fire station|fire brigade/, tags: ['node["amenity"~"^(police|fire_station)$"]','way["amenity"~"^(police|fire_station)$"]'] },
        { words: /water|drinking water|well/, tags: ['node["amenity"="drinking_water"]','node["man_made"="water_well"]','way["man_made"="water_well"]'] },
        { words: /food|grocery|supermarket/, tags: ['node["shop"~"^(supermarket|convenience|greengrocer)$"]','way["shop"~"^(supermarket|convenience|greengrocer)$"]'] },
        { words: /transport|bus|train|station/, tags: ['node["public_transport"="station"]','node["amenity"="bus_station"]','way["railway"="station"]'] },
        { words: /toilet|restroom/, tags: ['node["amenity"="toilets"]','way["amenity"="toilets"]'] },
        { words: /fuel|petrol|gas station/, tags: ['node["amenity"="fuel"]','way["amenity"="fuel"]'] }
      ];
      const selectedGroups = groups.filter(g => g.words.test(text));
      if (!selectedGroups.length) {
        const allLocal = await fetchLocalFacilities();
        const close = allLocal.filter(p => this.calcDistanceMeters(center.lat, center.lng, p.lat, p.lon) <= 25000);
        const toShow = close.length ? close : allLocal.slice(0, 5);
        this.showNearby(toShow, shouldFit);
        return toShow;
      }

      const tags = [...new Set(selectedGroups.flatMap(g => g.tags))];
      const cacheKey = `chandu_poi_${center.lat.toFixed(1)}_${center.lng.toFixed(1)}_${tags.join("|")}`;
      const groupIds = groups.map((g, i) => selectedGroups.includes(g) ? i : -1).filter(i => i >= 0);

      // Check local offline emergency database FIRST if it already has nearby places within 12 km (instant, 100% offline!)
      const preloadedLocal = await fetchLocalFacilities();
      const nearbyLocal = preloadedLocal.filter(p => this.calcDistanceMeters(center.lat, center.lng, p.lat, p.lon) <= 12000);
      if (nearbyLocal.length) {
        this.showNearby(nearbyLocal, shouldFit);
        if (status) status.textContent = `Offline Hub · ${nearbyLocal.length} nearby places within 12 km`;
        return nearbyLocal;
      }

      // Offline-first: if browser is offline, skip online search completely (0s latency)
      if (navigator.onLine) {
        if (status) status.textContent = "Searching nearby OpenStreetMap places…";
        try {
          const dlat = 12 / 111.0;
          const dlon = 12 / Math.max(111.0 * Math.cos(center.lat * Math.PI / 180), 15);
          const bbox = `${(center.lng - dlon).toFixed(5)},${(center.lat - dlat).toFixed(5)},${(center.lng + dlon).toFixed(5)},${(center.lat + dlat).toFixed(5)}`;
          const photonTag = /hospital/.test(text) ? "amenity:hospital"
            : /clinic|doctor|medical/.test(text) ? "amenity:clinic"
            : /pharmacy/.test(text) ? "amenity:pharmacy"
            : /shelter|evacuation|relief/.test(text) ? "amenity:shelter"
            : /police/.test(text) ? "amenity:police"
            : /fire/.test(text) ? "amenity:fire_station"
            : /water|well/.test(text) ? "amenity:drinking_water"
            : /fuel|petrol/.test(text) ? "amenity:fuel"
            : "amenity:hospital";
          const qWord = photonTag.split(":")[1].replace("_", " ");
          const pUrl = `https://photon.komoot.io/api/?q=${encodeURIComponent(qWord)}&osm_tag=${encodeURIComponent(photonTag)}&bbox=${bbox}&lat=${center.lat.toFixed(5)}&lon=${center.lng.toFixed(5)}&limit=25`;
          const response = await fetch(pUrl, { signal: AbortSignal.timeout(8000) });
          if (!response.ok) throw new Error(`OSM Photon returned ${response.status}`);
          const data = await response.json();
          const results = (data.features || []).map(f => ({
            id: `osm/${f.properties?.osm_id || f.properties?.name}`,
            name: f.properties?.name || `Unnamed ${qWord}`,
            category: qWord,
            lat: f.geometry?.coordinates?.[1],
            lon: f.geometry?.coordinates?.[0]
          })).filter(p => Number.isFinite(p.lat) && Number.isFinite(p.lon));
          if (results.length) {
            try { localStorage.setItem(cacheKey, JSON.stringify({ savedAt: Date.now(), groupIds, results })); } catch (_) {}
            this.showNearby(results);
            if (status) status.textContent = `OpenStreetMap results · ${results.length} places within 12 km`;
            return results;
          }
        } catch (_) {
          // Fall through immediately to offline cache + local emergency facilities
        }
      }

      // Check localStorage offline cache
      const cachedPlaces = new Map();
      try {
        for (let i = 0; i < localStorage.length; i++) {
          const key = localStorage.key(i);
          if (!key || !key.startsWith("chandu_poi_")) continue;
          const cached = JSON.parse(localStorage.getItem(key) || "null");
          if (!cached || !Array.isArray(cached.results)) continue;
          if (Array.isArray(cached.groupIds) && !cached.groupIds.some(id => groupIds.includes(id))) continue;
          for (const place of cached.results) {
            if (!Number.isFinite(place.lat) || !Number.isFinite(place.lon)) continue;
            if (this.calcDistanceMeters(center.lat, center.lng, place.lat, place.lon) <= 10000) {
              cachedPlaces.set(place.id || `${place.lat},${place.lon},${place.name}`, place);
            }
          }
        }
      } catch (_) {}
      const cachedResults = [...cachedPlaces.values()];
      if (cachedResults.length) {
        this.showNearby(cachedResults);
        if (status) status.textContent = `Offline · ${cachedResults.length} saved places within 10 km`;
        return cachedResults;
      }

      // Local server offline emergency database (closest 5 only, never zoom out globally)
      const localResults = preloadedLocal.slice(0, 5);
      if (localResults.length) {
        this.showNearby(localResults, shouldFit);
        if (status) status.textContent = `Offline Hub · ${localResults.length} closest preloaded facilities`;
        return localResults;
      }

      if (status) status.textContent = "Nearby search unavailable offline · no cached places for this area";
      return [];
    },

    showNearby(results, fitBounds = true) {
      if (this.nearbyLayer && this.map) this.map.removeLayer(this.nearbyLayer);
      this.nearbyLayer = L.layerGroup();
      results.forEach(place => {
        const marker = L.marker([place.lat, place.lon]).bindPopup(`<strong>${this.escapeHtml(place.name)}</strong><br>${this.escapeHtml(place.category)}<br><button onclick="SurvivalMap.routeToPlace(${place.lat},${place.lon},'${this.escapeHtml(place.name).replace(/'/g, "\\'")}')">Route here</button>`);
        marker.addTo(this.nearbyLayer);
      });
      this.nearbyLayer.addTo(this.map);
      if (fitBounds && results.length) {
        const origin = this.getUserOrCenterLocation();
        const pts = results.map(p => [p.lat, p.lon]);
        if (origin) pts.push([origin.lat, origin.lng]);
        this.map.fitBounds(L.latLngBounds(pts), { padding: [40, 40], maxZoom: 14 });
      }
    },

    routeToPlace(lat, lon, name) {
      const origin = this.getUserOrCenterLocation();
      this.plotAndDrawRoute([origin.lat, origin.lng], [lat, lon], name, "OpenStreetMap place");
    },

    sendToChat(label, lat, lon) {
      const input = document.getElementById("promptInput");
      if (!input) return;
      input.value = `Find nearby hospitals, clinics, pharmacies, shelters, police and fire stations, drinking water, groceries, and fuel around ${Number(lat).toFixed(5)}, ${Number(lon).toFixed(5)}. List all mapped places and distances, and mark them on the map.`;
      if (typeof window.setMode === "function") window.setMode("chat");
      input.focus();
    },
    toggleRoutingMode: function () {
      this.routingMode = !this.routingMode;
      const btn = document.getElementById("mapRouteToolBtn");
      if (btn) btn.classList.toggle("active", this.routingMode);

      const notice = document.getElementById("mapStatusText");
      if (this.routingMode) {
        if (notice) notice.textContent = "🎯 Routing Mode: Click destination anywhere on map";
      } else {
        if (notice) notice.textContent = "GPS Ready · Offline Mode";
      }
    },

    handleRoutingClick: function (latlng) {
      this.routingMode = false;
      const btn = document.getElementById("mapRouteToolBtn");
      if (btn) btn.classList.remove("active");

      const origin = this.getUserOrCenterLocation();
      this.plotAndDrawRoute(
        [origin.lat, origin.lng],
        [latlng.lat, latlng.lng],
        `Target Location [${latlng.lat.toFixed(4)}, ${latlng.lng.toFixed(4)}]`,
        "Custom Evacuation Destination"
      );
    },

    plotAndDrawRoute: function (startLatLng, endLatLng, destName, destDesc) {
      if (!this.map) return;

      const p1 = L.latLng(startLatLng[0], startLatLng[1]);
      const p2 = L.latLng(endLatLng[0], endLatLng[1]);

      const distM = p1.distanceTo(p2);
      const distKm = (distM / 1000).toFixed(2);
      const distMi = (distM * 0.000621371).toFixed(2);
      const bearing = Math.round(this.calculateBearing(p1.lat, p1.lng, p2.lat, p2.lng));
      const cardinal = this.getCardinalDirection(bearing);

      const walkMins = Math.max(1, Math.round((distM / 1000 / 4.2) * 60)); // 4.2 km/h
      const driveMins = Math.max(1, Math.round((distM / 1000 / 35.0) * 60)); // 35 km/h off-grid

      // Clear previous active route
      this.clearRoute();

      const routeGroup = L.layerGroup();

      // 1. Plot Start Pin
      const startIcon = L.divIcon({
        className: "custom-nav-pin",
        html: `<div style="background:#22c55e; width:26px; height:26px; border-radius:50%; display:flex; align-items:center; justify-content:center; color:#fff; font-size:12px; font-weight:bold; border:2px solid #fff; box-shadow:0 0 10px #22c55e;">A</div>`,
        iconSize: [26, 26],
        iconAnchor: [13, 13]
      });
      L.marker(p1, { icon: startIcon }).addTo(routeGroup).bindPopup("<strong>🟢 Route Origin</strong><br>Departing position");

      // 2. Plot Destination Pin
      const endIcon = L.divIcon({
        className: "custom-nav-pin",
        html: `<div style="background:#ef4444; width:30px; height:30px; border-radius:50%; display:flex; align-items:center; justify-content:center; color:#fff; font-size:14px; font-weight:bold; border:2px solid #fff; box-shadow:0 0 12px #ef4444;">🏁</div>`,
        iconSize: [30, 30],
        iconAnchor: [15, 15]
      });
      L.marker(p2, { icon: endIcon }).addTo(routeGroup).bindPopup(`
        <div style="font-size:12px; color:#181716;">
          <strong style="color:#ef4444; font-size:13px;">${this.escapeHtml(destName)}</strong><br>
          <span>${this.escapeHtml(destDesc || "")}</span><br>
          <span style="color:#666;">Distance: ${distKm} km · Bearing: ${bearing}° ${cardinal}</span>
        </div>
      `).openPopup();

      // Offline mode has no road graph, so show a direct bearing line and label it honestly.
      const offlineCorridorPoints = [p1, p2];

      // Glowing Route Polyline Layer
      const glowLine = L.polyline(offlineCorridorPoints, {
        color: "#38bdf8",
        weight: 8,
        opacity: 0.35,
        lineCap: "round"
      }).addTo(routeGroup);

      const coreLine = L.polyline(offlineCorridorPoints, {
        color: "#0284c7",
        weight: 4,
        opacity: 0.95,
        dashArray: "8, 7",
        lineCap: "round"
      }).addTo(routeGroup);

      // Attempt online road network snapping via public OSRM (100% Free, NO API KEY)
      fetch(`https://router.project-osrm.org/route/v1/driving/${p1.lng},${p1.lat};${p2.lng},${p2.lat}?overview=full&geometries=geojson&steps=true`, { signal: AbortSignal.timeout(5000) })
        .then(r => r.json())
        .then(data => {
          if (data && data.routes && data.routes[0]) {
            const osrmRoute = data.routes[0];
            const coords = osrmRoute.geometry.coordinates.map(c => [c[1], c[0]]);
            glowLine.setLatLngs(coords);
            coreLine.setLatLngs(coords);

            // Update with exact road distance
            const exactKm = (osrmRoute.distance / 1000).toFixed(2);
            const exactDrive = Math.max(1, Math.round(osrmRoute.duration / 60));
            this.updateNavHud(destName, exactKm, walkMins, exactDrive, bearing, cardinal, p1, p2, osrmRoute.legs[0]?.steps);
            const status = document.getElementById("mapStatusText");
            if (status) status.textContent = "Road route · online routing";
          }
        })
        .catch(() => {
          // The straight bearing remains available without claiming to follow roads.
          const status = document.getElementById("mapStatusText");
          if (status) status.textContent = "Offline · direct bearing only; road route data unavailable";
        });

      routeGroup.addTo(this.map);
      this.activeRouteLayer = routeGroup;

      // Fit map view to route bounds with padding
      this.map.fitBounds(L.latLngBounds([p1, p2]), { padding: [60, 60] });

      // Update Navigation HUD Card
      this.updateNavHud(destName, distKm, walkMins, driveMins, bearing, cardinal, p1, p2, null);
    },

    generateCorridorGeometry: function (p1, p2, bearing) {
      return [p1, p2];
    },

    updateNavHud: function (destName, distKm, walkMins, driveMins, bearing, cardinal, p1, p2, osrmSteps) {
      const hud = document.getElementById("mapNavHud");
      if (!hud) return;

      hud.style.display = "flex";
      document.getElementById("mapNavDestName").textContent = destName;
      document.getElementById("mapNavDistance").textContent = `${distKm} km`;
      document.getElementById("mapNavTime").textContent = `🚶 ~${walkMins}m · 🚗 ~${driveMins}m`;
      document.getElementById("mapNavBearing").textContent = `${bearing}° ${cardinal}`;

      const stepsContainer = document.getElementById("mapNavSteps");
      let stepsHtml = "";

      if (osrmSteps && osrmSteps.length > 0) {
        stepsHtml = osrmSteps.slice(0, 5).map((s, idx) => {
          const mod = s.maneuver?.modifier ? `(${s.maneuver.modifier})` : "";
          const name = s.name ? `on ${s.name}` : "";
          return `
            <div class="nav-step-item">
              <span class="nav-step-num">${idx + 1}.</span>
              <span>${s.maneuver?.type || 'Proceed'} ${mod} ${name} (${Math.round(s.distance)}m)</span>
            </div>
          `;
        }).join("");
      } else {
        stepsHtml = `
          <div class="nav-step-item"><span class="nav-step-num">!</span><span>Offline estimate: this is a straight-line bearing, not a road route. Obstacles and walkable roads are not included.</span></div>
          <div class="nav-step-item"><span class="nav-step-num">1.</span><span>From [${p1.lat.toFixed(4)}, ${p1.lng.toFixed(4)}], head ${cardinal} (${bearing}°) toward the marked destination.</span></div>
          <div class="nav-step-item"><span class="nav-step-num">2.</span><span>Direct distance is about ${distKm} km. Confirm a safe, passable route locally before travelling.</span></div>
          <div class="nav-step-item"><span class="nav-step-num">3.</span><span>Destination: [${p2.lat.toFixed(4)}, ${p2.lng.toFixed(4)}].</span></div>
        `;
      }

      stepsContainer.innerHTML = stepsHtml;

      // Store current route data for AI briefing button
      this.currentRouteData = {
        destName: destName,
        distKm: distKm,
        walkMins: walkMins,
        driveMins: driveMins,
        bearing: bearing,
        cardinal: cardinal,
        startLat: p1.lat,
        startLng: p1.lng,
        endLat: p2.lat,
        endLng: p2.lng
      };
    },

    clearRoute: function () {
      if (this.activeRouteLayer) {
        this.map.removeLayer(this.activeRouteLayer);
        this.activeRouteLayer = null;
      }
      const hud = document.getElementById("mapNavHud");
      if (hud) hud.style.display = "none";
    },

    briefAIOnRoute: function () {
      const r = this.currentRouteData;
      if (!r) return;

      const prompt = `MAP ROUTE GUIDANCE (offline path is a direct bearing, not verified roads):
- Destination: ${r.destName}
- Origin: [${r.startLat.toFixed(5)}, ${r.startLng.toFixed(5)}]
- Destination: [${r.endLat.toFixed(5)}, ${r.endLng.toFixed(5)}]
- Distance: ${r.distKm} km | Heading: ${r.bearing}° (${r.cardinal})
- Estimated Travel Time: ~${r.walkMins} mins foot march, ~${r.driveMins} mins vehicle.

Assess emergency triage, road hazard avoidance, off-grid water points along this transit corridor, and critical field protocols for reaching this destination safely.`;

      const input = document.getElementById("promptInput");
      if (input) {
        input.value = prompt;
        if (typeof window.setMode === "function") window.setMode("chat");
        input.focus();
        if (typeof window.handleSend === "function") window.handleSend();
      }
    },

    getUserOrCenterLocation: function () {
      if (this.userMarker) {
        return this.userMarker.getLatLng();
      }
      return this.map.getCenter();
    },

    calcDistanceMeters: function (lat1, lon1, lat2, lon2) {
      return L.latLng(lat1, lon1).distanceTo(L.latLng(lat2, lon2));
    },

    getCardinalDirection: function (bearing) {
      const dirs = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
      const index = Math.round((bearing % 360) / 22.5) % 16;
      return dirs[index];
    },

    // ─────────────────────────────────────────────────────────────
    // WAYPOINT & PERIMETER TOOLS
    // ─────────────────────────────────────────────────────────────

    addWaypoint: function (type, customName) {
      if (!this.map) return;
      const center = this.map.getCenter();
      const types = {
        shelter: { label: "Shelter / Safe House", icon: "🏠", color: "#4ade80" },
        water: { label: "Water Source", icon: "💧", color: "#38bdf8" },
        medical: { label: "Medical Aid", icon: "🏥", color: "#ef4444" },
        sos: { label: "SOS Extraction Point", icon: "🚨", color: "#f59e0b" },
        hazard: { label: "Danger / Hazard Area", icon: "⚠️", color: "#a855f7" }
      };

      const meta = types[type] || types.shelter;
      const name = customName || prompt(`Enter label for ${meta.label}:`, meta.label) || meta.label;

      const wp = {
        id: Date.now(),
        name: name,
        type: type,
        lat: center.lat,
        lng: center.lng,
        color: meta.color,
        icon: meta.icon
      };

      this.plotMarker(wp);
      this.saveWaypoint(wp);
      this.renderWaypointList();
    },

    plotMarker: function (wp) {
      const divIcon = L.divIcon({
        className: "custom-tactical-pin",
        html: `<div style="background:${wp.color}; width:28px; height:28px; border-radius:50%; display:flex; align-items:center; justify-content:center; border:2px solid #fff; box-shadow:0 0 10px ${wp.color}; font-size:14px; cursor:pointer;">${wp.icon}</div>`,
        iconSize: [28, 28],
        iconAnchor: [14, 14]
      });

      const marker = L.marker([wp.lat, wp.lng], { icon: divIcon, draggable: true }).addTo(this.map);

      marker.bindPopup(`
        <div style="font-size:12px; font-family:sans-serif; color:#181716; min-width:150px;">
          <strong style="color:${wp.color}; font-size:13px;">${wp.icon} ${this.escapeHtml(wp.name)}</strong><br>
          <span style="color:#666;">Lat: ${wp.lat.toFixed(5)}, Lon: ${wp.lng.toFixed(5)}</span><br>
          <div style="margin-top:6px; display:flex; gap:6px;">
            <button onclick="SurvivalMap.plotAndDrawRoute([SurvivalMap.getUserOrCenterLocation().lat, SurvivalMap.getUserOrCenterLocation().lng], [${wp.lat}, ${wp.lng}], '${this.escapeHtml(wp.name)}', 'Saved Waypoint')" style="padding:3px 8px; font-size:11px; background:#0284c7; color:#fff; border:none; border-radius:4px; cursor:pointer;">🛣️ Route Here</button>
            <button onclick="SurvivalMap.deleteWaypoint(${wp.id})" style="padding:3px 8px; font-size:11px; background:#ef4444; color:#fff; border:none; border-radius:4px; cursor:pointer;">Delete</button>
          </div>
        </div>
      `);

      marker.wpId = wp.id;
      this.markers.push(marker);
    },

    addPerimeter: function (radiusMeters = 2000) {
      if (!this.map) return;
      const center = this.map.getCenter();
      const circle = L.circle([center.lat, center.lng], {
        color: "#ef4444",
        fillColor: "#ef4444",
        fillOpacity: 0.18,
        radius: radiusMeters,
        weight: 2,
        dashArray: "6, 6"
      }).addTo(this.map);

      circle.bindPopup(`
        <div style="font-size:12px; color:#181716;">
          <strong style="color:#ef4444;">⚠️ Danger / Evacuation Perimeter</strong><br>
          Radius: ${radiusMeters >= 1000 ? (radiusMeters / 1000).toFixed(1) + " km" : radiusMeters + " m"}<br>
          Area: ${(Math.PI * Math.pow(radiusMeters / 1000, 2)).toFixed(2)} km²
        </div>
      `);

      this.perimeters.push(circle);
    },

    clearPerimeters: function () {
      this.perimeters.forEach((p) => this.map.removeLayer(p));
      this.perimeters = [];
    },

    toggleMeasure: function () {
      this.measureMode = !this.measureMode;
      const btn = document.getElementById("mapMeasureBtn");
      if (btn) btn.classList.toggle("active", this.measureMode);

      if (!this.measureMode) {
        if (this.measureLine) this.map.removeLayer(this.measureLine);
        this.measurePoints = [];
        this.measureLine = null;
        const out = document.getElementById("mapMeasureOutput");
        if (out) out.style.display = "none";
      } else {
        const out = document.getElementById("mapMeasureOutput");
        if (out) {
          out.style.display = "block";
          out.textContent = "Click point A then point B on map...";
        }
      }
    },

    handleMeasureClick: function (latlng) {
      this.measurePoints.push(latlng);
      if (this.measurePoints.length === 1) {
        const out = document.getElementById("mapMeasureOutput");
        if (out) out.textContent = "Click point B to calculate distance & bearing...";
      } else if (this.measurePoints.length === 2) {
        const p1 = this.measurePoints[0];
        const p2 = this.measurePoints[1];

        if (this.measureLine) this.map.removeLayer(this.measureLine);
        this.measureLine = L.polyline([p1, p2], {
          color: "#d97757",
          weight: 3,
          dashArray: "4, 6"
        }).addTo(this.map);

        const distM = p1.distanceTo(p2);
        const distKm = (distM / 1000).toFixed(2);
        const distMi = (distM * 0.000621371).toFixed(2);
        const bearing = Math.round(this.calculateBearing(p1.lat, p1.lng, p2.lat, p2.lng));
        const walkTimeMin = Math.round((distM / 1000 / 4.0) * 60);

        const out = document.getElementById("mapMeasureOutput");
        if (out) {
          out.innerHTML = `<strong>📏 Distance:</strong> ${distKm} km (${distMi} mi) &nbsp;|&nbsp; <strong>🧭 Bearing:</strong> ${bearing}° &nbsp;|&nbsp; <strong>🚶 Walk:</strong> ~${walkTimeMin} min`;
        }
        this.measurePoints = [];
      }
    },

    calculateBearing: function (lat1, lon1, lat2, lon2) {
      const toRad = (d) => (d * Math.PI) / 180;
      const toDeg = (r) => (r * 180) / Math.PI;
      const y = Math.sin(toRad(lon2 - lon1)) * Math.cos(toRad(lat2));
      const x =
        Math.cos(toRad(lat1)) * Math.sin(toRad(lat2)) -
        Math.sin(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.cos(toRad(lon2 - lon1));
      return (toDeg(Math.atan2(y, x)) + 360) % 360;
    },

    searchLocation: function (query) {
      if (!query || !this.map) return;
      query = query.trim();

      const coordMatch = query.match(/^(-?\d+(\.\d+)?)[,\s]+(-?\d+(\.\d+)?)$/);
      if (coordMatch) {
        const lat = parseFloat(coordMatch[1]);
        const lon = parseFloat(coordMatch[3]);
        this.map.setView([lat, lon], 15);
        L.popup().setLatLng([lat, lon]).setContent(`<strong>📍 Pinned:</strong> ${lat}, ${lon}`).openOn(this.map);
        return;
      }

      const qLower = query.toLowerCase();
      const offlineHit = this.OFFLINE_CITIES.find(
        (c) => c.name.toLowerCase().includes(qLower) || c.country.toLowerCase().includes(qLower)
      );

      if (offlineHit) {
        this.map.setView([offlineHit.lat, offlineHit.lon], 13);
        L.popup().setLatLng([offlineHit.lat, offlineHit.lon]).setContent(`<strong>📍 ${offlineHit.name}, ${offlineHit.country}</strong><br><span style="color:#666;">${offlineHit.type}</span>`).openOn(this.map);
        return;
      }

      fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&limit=1`)
        .then((r) => r.json())
        .then((data) => {
          if (data && data.length > 0) {
            const hit = data[0];
            const lat = parseFloat(hit.lat);
            const lon = parseFloat(hit.lon);
            this.map.setView([lat, lon], 15);
            L.popup().setLatLng([lat, lon]).setContent(`<strong>📍 ${this.escapeHtml(hit.display_name)}</strong>`).openOn(this.map);
          } else {
            alert(`Location "${query}" not found in offline database. Enter coordinates (lat, lon).`);
          }
        })
        .catch(() => {
          alert(`Offline mode: Enter numeric GPS coordinates (lat, lon) directly.`);
        });
    },

    saveWaypoint: function (wp) {
      const stored = this.getStoredWaypoints();
      stored.unshift(wp);
      localStorage.setItem("chandu_survival_waypoints", JSON.stringify(stored.slice(0, 50)));
    },

    getStoredWaypoints: function () {
      try {
        return JSON.parse(localStorage.getItem("chandu_survival_waypoints")) || [];
      } catch (e) {
        return [];
      }
    },

    loadWaypoints: function () {
      const stored = this.getStoredWaypoints();
      stored.forEach((wp) => this.plotMarker(wp));
      this.renderWaypointList();
    },

    deleteWaypoint: function (id) {
      let stored = this.getStoredWaypoints();
      stored = stored.filter((w) => w.id !== id);
      localStorage.setItem("chandu_survival_waypoints", JSON.stringify(stored));

      const idx = this.markers.findIndex((m) => m.wpId === id);
      if (idx !== -1) {
        this.map.removeLayer(this.markers[idx]);
        this.markers.splice(idx, 1);
      }
      this.renderWaypointList();
    },

    jumpToWaypoint: function (id) {
      const stored = this.getStoredWaypoints();
      const wp = stored.find((w) => w.id === id);
      if (wp && this.map) {
        this.map.setView([wp.lat, wp.lng], 16);
      }
    },

    renderWaypointList: function () {
      const listEl = document.getElementById("mapWaypointList");
      if (!listEl) return;
      const stored = this.getStoredWaypoints();
      if (!stored.length) {
        listEl.innerHTML = '<span style="font-size:11.5px; color:var(--text-faint);">No waypoints marked yet. Use buttons above to drop survival markers or route to nearest hospital.</span>';
        return;
      }
      listEl.innerHTML = stored
        .map(
          (wp) => `
        <div class="map-wp-item" onclick="SurvivalMap.jumpToWaypoint(${wp.id})">
          <span style="font-size:14px;">${wp.icon}</span>
          <div style="flex:1; min-width:0;">
            <div style="font-weight:600; font-size:12px; color:var(--text-main); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${this.escapeHtml(wp.name)}</div>
            <div style="font-size:10.5px; color:var(--text-faint); font-family:var(--font-mono);">${wp.lat.toFixed(4)}, ${wp.lng.toFixed(4)}</div>
          </div>
          <button class="map-wp-del" onclick="event.stopPropagation(); SurvivalMap.plotAndDrawRoute([SurvivalMap.getUserOrCenterLocation().lat, SurvivalMap.getUserOrCenterLocation().lng], [${wp.lat}, ${wp.lng}], '${this.escapeHtml(wp.name)}', 'Saved Waypoint')" title="Route Here" style="color:#0284c7;">🛣️</button>
          <button class="map-wp-del" onclick="event.stopPropagation(); SurvivalMap.deleteWaypoint(${wp.id})" title="Delete">✕</button>
        </div>
      `
        )
        .join("");
    },

    escapeHtml: function (str) {
      return (str || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }
  };

  global.SurvivalMap = SurvivalMap;
})(window);



