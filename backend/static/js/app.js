// Utility per formattare date
function formatDate(isoStr) {
    if (!isoStr) return "--";
    try {
        const d = new Date(isoStr);
        return d.toLocaleString('it-IT', {
            day: '2-digit',
            month: '2-digit',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit'
        });
    } catch {
        return isoStr;
    }
}

// Utility per formattare durate in italiano: minuti, poi ore, oltre le 24 ore giorni e ore
function formatDurationItalian(minutes) {
    if (minutes === null || minutes === undefined || isNaN(minutes)) return "--";
    const m = Math.round(Number(minutes));
    if (m < 0) return "--";
    if (m === 0) return "meno di un minuto";
    if (m >= 1440) {
        const days = Math.floor(m / 1440);
        const restH = Math.floor((m % 1440) / 60);
        const dStr = days === 1 ? "1 giorno" : `${days} giorni`;
        if (restH === 0) return dStr;
        return `${dStr} e ${restH === 1 ? "1 ora" : `${restH} ore`}`;
    }
    const hours = Math.floor(m / 60);
    const mins = m % 60;
    if (hours === 0) {
        return mins === 1 ? "1 minuto" : `${mins} minuti`;
    }
    const hStr = hours === 1 ? "1 ora" : `${hours} ore`;
    if (mins === 0) {
        return hStr;
    }
    const mStr = mins === 1 ? "1 minuto" : `${mins} minuti`;
    return `${hStr} e ${mStr}`;
}
window.formatDurationItalian = formatDurationItalian;

// Utility per formattare orario scariche fulmini in italiano naturale
function formatLightningTimeIt(val) {
    if (!val || val === '--' || val === 'null' || val === 'None' || val === 'Nessuna recente') return "Nessuna recente";
    try {
        let d;
        if (typeof val === 'number') {
            d = new Date(val * 1000);
        } else if (typeof val === 'string' && /^\d+$/.test(val.trim())) {
            d = new Date(parseInt(val.trim()) * 1000);
        } else {
            d = new Date(val);
        }
        if (isNaN(d.getTime())) return val;

        const now = new Date();
        const diffMin = Math.max(0, Math.floor((now - d) / 60000));
        const timeStr = d.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });

        const isToday = d.toDateString() === now.toDateString();
        const yesterday = new Date(now);
        yesterday.setDate(now.getDate() - 1);
        const isYesterday = d.toDateString() === yesterday.toDateString();

        if (isToday) {
            let rel = '';
            if (diffMin < 1) rel = ' (meno di 1 min fa)';
            else if (diffMin === 1) rel = ' (1 min fa)';
            else if (diffMin < 60) rel = ` (${diffMin} min fa)`;
            else if (diffMin < 120) rel = ' (1 ora fa)';
            else if (diffMin < 1440) rel = ` (${Math.floor(diffMin / 60)} ore fa)`;
            return `Oggi alle ${timeStr}${rel}`;
        } else if (isYesterday) {
            return `Ieri alle ${timeStr}`;
        } else {
            const dateStr = d.toLocaleDateString('it-IT', { day: 'numeric', month: 'short' });
            return `${dateStr} alle ${timeStr}`;
        }
    } catch {
        return val;
    }
}
window.formatLightningTimeIt = formatLightningTimeIt;

// Live polling per la Dashboard principale
function startDashboardPolling() {
    function update() {
        if (document.hidden) return;
        fetch('/api/live')
            .then(r => r.json())
            .then(d => {
                if (!d) return;

                // Aggiorna badge stato stazione
                const badgeEl = document.getElementById('status-badge');
                if (badgeEl && d.status_info) {
                    badgeEl.className = 'status-pill ' + d.status_info.badge_class;
                    badgeEl.innerText = d.status_info.text;
                }

                if (d.status_info && typeof setLiveIndicator === 'function') {
                    setLiveIndicator(!!d.status_info.is_online);
                }

                if (d.message) return;
                
                // Aggiorna timestamp
                const tsEl = document.getElementById('ts');
                if (tsEl && d.timestamp) {
                    tsEl.innerText = new Date(d.timestamp).toLocaleString('it-IT', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
                }

                // Esterno
                if (d.temp_c !== undefined) {
                    const el = document.getElementById('temp_c');
                    if (el) el.innerText = d.temp_c;
                    const heroT = document.getElementById('hero_temp_val');
                    if (heroT) heroT.innerText = d.temp_c;
                }
                if (d.apparent_temp_c !== undefined) {
                    const el = document.getElementById('apparent_temp_badge');
                    if (el) el.innerText = 'Percepita: ' + d.apparent_temp_c + '°C';
                    const heroApp = document.getElementById('hero_apparent_val');
                    if (heroApp) heroApp.innerText = d.apparent_temp_c + '°C';
                }
                if (d.humidity !== undefined) {
                    const el = document.getElementById('humidity');
                    if (el) el.innerText = d.humidity + ' %';
                    const heroHum = document.getElementById('hero_hum_val');
                    if (heroHum) heroHum.innerText = d.humidity + '%';
                }
                if (d.dew_point_c !== undefined) {
                    const el = document.getElementById('dew_point');
                    if (el) el.innerText = d.dew_point_c + ' °C';
                    const heroDew = document.getElementById('hero_dew_val');
                    if (heroDew) heroDew.innerText = d.dew_point_c;
                }
                if (d.pressure_rel_hpa !== undefined) {
                    const el = document.getElementById('press_rel');
                    if (el) el.innerText = d.pressure_rel_hpa + ' hPa';
                    const heroPress = document.getElementById('hero_press_val');
                    if (heroPress) heroPress.innerHTML = d.pressure_rel_hpa + ' <small>hPa</small>';
                }
                if (d.pressure_trend && d.pressure_trend.text) {
                    const el = document.getElementById('press_trend');
                    if (el) el.innerText = d.pressure_trend.text;
                    const heroTrend = document.getElementById('hero_trend_val');
                    if (heroTrend) heroTrend.innerText = d.pressure_trend.text;
                }

                // Vento & Bussola
                if (d.wind_speed_kmh !== undefined) {
                    const el = document.getElementById('wind_spd');
                    if (el) el.innerText = d.wind_speed_kmh;
                    const heroWind = document.getElementById('hero_wind_val');
                    if (heroWind) heroWind.innerHTML = d.wind_speed_kmh + ' <small>km/h</small>';
                }
                if (d.wind_gust_kmh !== undefined) {
                    const el = document.getElementById('wind_gst');
                    if (el) el.innerText = d.wind_gust_kmh + ' km/h';
                }
                if (d.max_daily_gust_kmh !== undefined) {
                    const el = document.getElementById('max_gust');
                    if (el) el.innerText = d.max_daily_gust_kmh + ' km/h';
                    const heroGust = document.getElementById('hero_gust_val');
                    if (heroGust) heroGust.innerText = d.max_daily_gust_kmh;
                }
                if (d.wind_name) {
                    const nm = document.getElementById('hero_dir_name');
                    if (nm) nm.innerText = d.wind_name.name;
                    const dv = document.getElementById('hero_dir_val');
                    const noDir = d.wind_name.calm || d.wind_dir_deg === null || d.wind_dir_deg === undefined;
                    if (dv) dv.innerText = noDir ? '' : Math.round(d.wind_dir_deg) + '°';
                }
                if (d.wind_dir_deg !== undefined) {
                    const el = document.getElementById('wind_dir');
                    if (el) el.innerText = d.wind_dir_deg + '°';
                    const needle = document.getElementById('compass_needle');
                    if (needle) {
                        needle.style.transform = 'rotate(' + d.wind_dir_deg + 'deg)';
                    }
                }

                // Pioggia
                if (d.rain_rate_mm_hr !== undefined) {
                    const el = document.getElementById('rain_rate');
                    if (el) el.innerText = d.rain_rate_mm_hr;
                    const heroRate = document.getElementById('hero_rain_rate_val');
                    if (heroRate) heroRate.innerText = d.rain_rate_mm_hr;
                }
                if (d.daily_rain_mm !== undefined) {
                    const el = document.getElementById('rain_day');
                    if (el) el.innerText = d.daily_rain_mm + ' mm';
                    const heroRainDay = document.getElementById('hero_rain_day_val');
                    if (heroRainDay) heroRainDay.innerHTML = d.daily_rain_mm + ' <small>mm</small>';
                }
                if (d.yearly_rain_mm !== undefined) {
                    const el = document.getElementById('rain_year');
                    if (el) el.innerText = d.yearly_rain_mm + ' mm';
                }

                // Sole & UV
                if (d.solar_radiation !== undefined) {
                    const el = document.getElementById('solar');
                    if (el) el.innerText = d.solar_radiation + ' W/m²';
                }
                if (d.uv_index !== undefined) {
                    const el = document.getElementById('uv_val');
                    if (el) el.innerText = d.uv_index;
                    const pointer = document.getElementById('uv_pointer');
                    if (pointer) {
                        const pct = Math.min(100, Math.round((d.uv_index / 12) * 100));
                        pointer.style.left = pct + '%';
                    }
                }
                if (d.vpd !== undefined && d.vpd !== null) {
                    const el = document.getElementById('vpd');
                    if (el) el.innerText = d.vpd + ' kPa';
                } else if (d.vpd === null) {
                    const el = document.getElementById('vpd');
                    if (el) el.innerText = '-- kPa';
                }

                // Clima Interno (Casa)
                if (d.temp_in_c !== undefined) {
                    const el = document.getElementById('temp_in_c');
                    if (el) el.innerText = d.temp_in_c;
                }
                if (d.humidity_in !== undefined) {
                    const el = document.getElementById('humidity_in');
                    if (el) el.innerText = d.humidity_in + ' %';
                }

                // Fulmini WH57 & Analisi Trend Live
                const lInfo = (d.analytics && d.analytics.lightning) ? d.analytics.lightning : d.lightning_analytics;
                const lDistVal = document.getElementById('lightning_dist_val');
                const lBadge = document.getElementById('lightning_badge');
                const lTrendDesc = document.getElementById('lightning_trend_desc');
                const lTime = document.getElementById('lightning_time');
                const lClosest = document.getElementById('lightning_closest');
                const lCountToday = document.getElementById('lightning_count_today');
                const lArrow = document.getElementById('lightning_trend_arrow');
                const lTimeline = document.getElementById('lightning_timeline_list');
                const lThreatPill = document.getElementById('lightning_threat_pill');

                if (lInfo) {
                    if (lDistVal) {
                        if (lInfo.current_distance_km !== null && lInfo.current_distance_km !== undefined) {
                            lDistVal.innerHTML = lInfo.current_distance_km + ' <span class="unit">km</span>';
                        } else {
                            lDistVal.innerHTML = (lInfo.count_today || 0) + ' <span class="unit">Scariche Oggi</span>';
                        }
                    }
                    if (lArrow) {
                        lArrow.innerText = lInfo.trend_arrow || '';
                    }
                    if (lBadge) {
                        lBadge.className = 'sub-badge ' + (lInfo.trend_badge || 'badge-neutral');
                        lBadge.innerText = (lInfo.trend_icon ? lInfo.trend_icon + ' ' : '') + (lInfo.trend_label || 'WH57 • Standby');
                    }
                    if (lTrendDesc) {
                        lTrendDesc.innerText = lInfo.trend_desc || 'Nessun fronte attivo';
                        if (lInfo.trend === 'approaching') {
                            lTrendDesc.style.color = 'var(--danger)';
                        } else if (lInfo.trend === 'moving_away') {
                            lTrendDesc.style.color = 'var(--info)';
                        } else {
                            lTrendDesc.style.color = 'inherit';
                        }
                    }
                    if (lTime) {
                        if (lInfo.last_strike_formatted) {
                            lTime.innerText = lInfo.last_strike_formatted;
                        } else if (lInfo.last_strike_time) {
                            lTime.innerText = formatLightningTimeIt(lInfo.last_strike_time);
                        }
                    }
                    if (lClosest) {
                        if (lInfo.closest_km_today !== null && lInfo.closest_km_today !== undefined) {
                            const sub = lInfo.closest_time_formatted ? ' <span style="font-weight: normal; color: var(--text-dim); font-size: 0.78rem;">(' + lInfo.closest_time_formatted + ')</span>' : '';
                            lClosest.innerHTML = lInfo.closest_km_today + ' km' + sub;
                        } else {
                            lClosest.innerHTML = '<span style="color: var(--text-muted); font-size: 0.85rem;">--</span>';
                        }
                    }
                    if (lCountToday) {
                        const c1h = lInfo.count_1h > 0 ? ' <span style="font-weight: normal; color: var(--accent); font-size: 0.78rem;">(' + lInfo.count_1h + ' nell\'ultima ora)</span>' : '';
                        lCountToday.innerHTML = (lInfo.count_today || 0) + c1h;
                    }
                    if (lTimeline && lInfo.recent_strikes && lInfo.recent_strikes.length > 0) {
                        lTimeline.innerHTML = lInfo.recent_strikes.slice(0, 4).map(st => `
                            <div class="lightning-strike-row" style="display: flex; justify-content: space-between; align-items: center; background: rgba(255,255,255,0.03); padding: 4px 8px; border-radius: 6px; font-size: 0.82rem;">
                                <div style="display: flex; align-items: center; gap: 6px;">
                                    <span>⚡</span>
                                    <span>${st.time_formatted || formatLightningTimeIt(st.strike_time)}</span>
                                </div>
                                <div>
                                    <span class="badge-km" style="font-weight: 600; background: rgba(234, 179, 8, 0.15); color: #fde047; padding: 2px 6px; border-radius: 4px;">${st.distance_km} km</span>
                                </div>
                            </div>
                        `).join('');
                    }
                    if (lThreatPill) {
                        if (lInfo.is_storm_active) {
                            lThreatPill.style.display = 'inline-block';
                            lThreatPill.className = 'threat-pill ' + (lInfo.threat_badge || 'badge-danger');
                            lThreatPill.innerText = lInfo.threat_label || 'TEMPORALE VICINO';
                        } else {
                            lThreatPill.style.display = 'none';
                        }
                    }
                } else {
                    if (lTime) {
                        if (d.lightning_last_time_fmt) {
                            lTime.innerText = d.lightning_last_time_fmt;
                        } else if (d.lightning_last_time) {
                            lTime.innerText = formatLightningTimeIt(d.lightning_last_time);
                        }
                    }
                    if (d.lightning_count !== undefined && lCountToday) {
                        lCountToday.innerText = d.lightning_count;
                    }
                }


                // ANALYTICS & SMART ADVICE
                if (d.analytics) {
                    const a = d.analytics;

                    // Condizione Cielo & Sky Theme Hero Animato
                    if (a.current_condition) {
                        const cc = a.current_condition;
                        const heroCard = document.getElementById('hero_weather_card');
                        if (heroCard && cc.sky_theme) {
                            heroCard.className = 'weather-hero-card ' + cc.sky_theme;
                        }
                        const heroIcon = document.getElementById('hero_sky_icon');
                        if (heroIcon && cc.icon) heroIcon.innerText = cc.icon;
                        const heroTitle = document.getElementById('hero_condition_title');
                        if (heroTitle && cc.title) heroTitle.innerText = cc.title;
                        const heroDesc = document.getElementById('hero_condition_desc');
                        if (heroDesc && cc.desc) heroDesc.innerText = cc.desc;
                    }

                    // Nowcasting Zambretti
                    if (a.zambretti) {
                        const nIcon = document.getElementById('nowcast_icon');
                        const nText = document.getElementById('nowcast_text');
                        const nDesc = document.getElementById('nowcast_desc');
                        if (nIcon) nIcon.innerText = a.zambretti.icon;
                        if (nText) nText.innerText = a.zambretti.text;
                        if (nDesc) nDesc.innerText = a.zambretti.desc;
                    }

                    // Consigli Comfort & Smart Advice
                    if (a.comfort) {
                        // 1. Finestre
                        if (a.comfort.window) {
                            const w = a.comfort.window;
                            const wCard = document.getElementById('card_window');
                            const wIcon = document.getElementById('window_icon');
                            const wBadge = document.getElementById('window_badge');
                            const wBadgeTxt = document.getElementById('window_badge_text');
                            const wDesc = document.getElementById('window_desc');
                            if (wIcon) wIcon.innerText = w.icon || '🪟';
                            if (wBadgeTxt) wBadgeTxt.innerText = w.title || 'Aerazione Normale';
                            else if (wBadge) wBadge.innerText = w.title || 'Aerazione Normale';
                            if (wBadge && w.badge_class) {
                                wBadge.className = 'comfort-status-badge ' + w.badge_class;
                            }
                            if (wCard && w.badge_class) {
                                const st = w.badge_class.replace('badge-', 'card-state-');
                                wCard.className = 'comfort-pill-card ' + st;
                            }
                            if (wDesc) wDesc.innerText = w.desc || '';
                        }
                        // 2. Bucato
                        if (a.comfort.laundry) {
                            const l = a.comfort.laundry;
                            const lCard = document.getElementById('card_laundry');
                            const lIcon = document.getElementById('laundry_icon');
                            const lBadge = document.getElementById('laundry_badge');
                            const lBadgeTxt = document.getElementById('laundry_badge_text');
                            const lTimeChip = document.getElementById('laundry_time');
                            const lTimeVal = document.getElementById('laundry_time_val');
                            const lDesc = document.getElementById('laundry_desc');
                            if (lIcon) lIcon.innerText = l.icon || '🧺';
                            if (lBadgeTxt) lBadgeTxt.innerText = l.title || 'Indice Bucato';
                            else if (lBadge) lBadge.innerText = l.title || 'Indice Bucato';
                            if (lBadge && l.badge_class) {
                                lBadge.className = 'comfort-status-badge ' + l.badge_class;
                            }
                            if (lCard && l.badge_class) {
                                const st = l.badge_class.replace('badge-', 'card-state-');
                                lCard.className = 'comfort-pill-card ' + st;
                            }
                            if (lTimeVal) lTimeVal.innerText = l.time_estimate || '--';
                            if (lDesc) lDesc.innerText = l.desc || '';
                        }
                        // 3. Humidex
                        if (a.comfort.humidex) {
                            const h = a.comfort.humidex;
                            const hCard = document.getElementById('card_humidex');
                            const hIcon = document.getElementById('humidex_icon');
                            const hBadge = document.getElementById('humidex_badge');
                            const hBadgeTxt = document.getElementById('humidex_badge_text');
                            const hDewVal = document.getElementById('humidex_dew_val');
                            const hDesc = document.getElementById('humidex_desc');
                            if (hIcon) hIcon.innerText = h.icon || '😊';
                            if (hBadgeTxt) hBadgeTxt.innerText = h.text || 'Normale';
                            else if (hBadge) hBadge.innerText = h.text || 'Normale';
                            if (hBadge && h.badge_class) {
                                hBadge.className = 'comfort-status-badge ' + h.badge_class;
                            }
                            if (hCard && h.badge_class) {
                                const st = h.badge_class.replace('badge-', 'card-state-');
                                hCard.className = 'comfort-pill-card ' + st;
                            }
                            if (hDewVal && a.dew_point_c !== undefined) {
                                hDewVal.innerText = 'Rugiada ' + a.dew_point_c + '°C';
                            }
                            if (hDesc) {
                                if (h.value !== undefined && h.value !== null) {
                                    hDesc.innerText = `Humidex a ${h.value}. Punto di rugiada: ${a.dew_point_c !== undefined ? a.dew_point_c + '°C' : '--'}.`;
                                } else {
                                    hDesc.innerText = `Punto di rugiada: ${a.dew_point_c !== undefined ? a.dew_point_c + '°C' : '--'}.`;
                                }
                            }
                        }
                        // 4. Outdoor
                        if (a.comfort.outdoor) {
                            const o = a.comfort.outdoor;
                            const oCard = document.getElementById('card_outdoor');
                            const oIcon = document.getElementById('outdoor_icon');
                            const oBadge = document.getElementById('outdoor_badge');
                            const oBadgeTxt = document.getElementById('outdoor_badge_text');
                            const oDesc = document.getElementById('outdoor_desc');
                            if (oIcon) oIcon.innerText = o.icon || '🏃';
                            if (oBadgeTxt) oBadgeTxt.innerText = o.title || 'Buono';
                            else if (oBadge) oBadge.innerText = o.title || 'Buono';
                            if (oBadge && o.badge_class) {
                                oBadge.className = 'comfort-status-badge ' + o.badge_class;
                            }
                            if (oCard && o.badge_class) {
                                const st = o.badge_class.replace('badge-', 'card-state-');
                                oCard.className = 'comfort-pill-card ' + st;
                            }
                            if (oDesc) oDesc.innerText = o.desc || '';
                        }
                        // 5. Indoor Comfort
                        if (a.comfort.indoor) {
                            const ind = a.comfort.indoor;
                            // Tab 3 Smart advice
                            const iCard = document.getElementById('card_indoor');
                            const iIcon = document.getElementById('indoor_icon');
                            const iBadge = document.getElementById('indoor_badge');
                            const iBadgeTxt = document.getElementById('indoor_badge_text');
                            const iDeltaChip = document.getElementById('indoor_delta_chip');
                            const iDeltaVal = document.getElementById('indoor_delta_val');
                            const iDesc = document.getElementById('indoor_desc');
                            if (iIcon) iIcon.innerText = ind.icon || '🏠';
                            if (iBadgeTxt) iBadgeTxt.innerText = ind.title || 'In attesa';
                            else if (iBadge) iBadge.innerText = ind.title || 'In attesa';
                            if (iBadge && ind.badge_class) {
                                iBadge.className = 'comfort-status-badge ' + ind.badge_class;
                            }
                            if (iCard && ind.badge_class) {
                                const st = ind.badge_class.replace('badge-', 'card-state-');
                                iCard.className = 'comfort-pill-card ' + st;
                            }
                            if (iDeltaChip && iDeltaVal) {
                                if (ind.diff_c !== null && ind.diff_c !== undefined) {
                                    iDeltaVal.innerText = `Δ ${(ind.diff_c > 0 ? '+' : '') + ind.diff_c}°C`;
                                    iDeltaChip.style.display = 'inline-flex';
                                } else {
                                    iDeltaChip.style.display = 'none';
                                }
                            }
                            if (iDesc) iDesc.innerText = ind.desc || '--';

                            // Tab 1 Weather Overview Card
                            const badge = document.getElementById('indoor_comfort_badge');
                            const dText = document.getElementById('indoor_delta_text');
                            const sDesc = document.getElementById('indoor_status_desc');
                            const dBadge = document.getElementById('indoor_delta_badge');
                            if (badge) {
                                badge.className = 'sub-badge ' + (ind.badge_class || '');
                                badge.innerText = `${ind.icon || '🏠'} ${ind.title || 'Ambiente Casa'}`;
                            }
                            if (dText) dText.innerText = ind.delta_text || '--';
                            if (sDesc) sDesc.innerText = ind.desc || '--';
                            if (dBadge) {
                                dBadge.className = 'delta-badge ' + (ind.diff_c > 0 ? 'warmer' : (ind.diff_c < 0 ? 'cooler' : 'neutral'));
                                dBadge.innerText = (ind.diff_c !== null && ind.diff_c !== undefined) ? (ind.diff_c > 0 ? `+${ind.diff_c}°C` : `${ind.diff_c}°C`) : '--';
                            }
                        }
                    }

                    // Punto rugiada interno
                    if (a.dew_point_in_c !== undefined) {
                        const dpIn = document.getElementById('dew_point_in');
                        if (dpIn) dpIn.innerText = a.dew_point_in_c !== null ? a.dew_point_in_c + ' °C' : '-- °C';
                    }

                    // Estremi di Oggi & vs Ieri
                    if (a.today_extremes) {
                        const tMin = document.getElementById('today_min');
                        const tMinTime = document.getElementById('today_min_time');
                        const tMax = document.getElementById('today_max');
                        const tMaxTime = document.getElementById('today_max_time');
                        if (tMin && a.today_extremes.temp_min !== null) tMin.innerText = a.today_extremes.temp_min + '°C';
                        if (tMinTime && a.today_extremes.temp_min_time) tMinTime.innerText = a.today_extremes.temp_min_time;
                        if (tMax && a.today_extremes.temp_max !== null) tMax.innerText = a.today_extremes.temp_max + '°C';
                        if (tMaxTime && a.today_extremes.temp_max_time) tMaxTime.innerText = a.today_extremes.temp_max_time;

                        const heroMin = document.getElementById('hero_today_min');
                        if (heroMin && a.today_extremes.temp_min !== null) heroMin.innerText = 'Min ' + a.today_extremes.temp_min + '°';
                        const heroMax = document.getElementById('hero_today_max');
                        if (heroMax && a.today_extremes.temp_max !== null) heroMax.innerText = 'Max ' + a.today_extremes.temp_max + '°';

                        // Estremi Casa
                        const inMin = document.getElementById('today_in_min');
                        const inMinTime = document.getElementById('today_in_min_time');
                        const inMax = document.getElementById('today_in_max');
                        const inMaxTime = document.getElementById('today_in_max_time');
                        if (inMin && a.today_extremes.temp_in_min !== null && a.today_extremes.temp_in_min !== undefined) inMin.innerText = a.today_extremes.temp_in_min + '°C';
                        if (inMinTime && a.today_extremes.temp_in_min_time) inMinTime.innerText = a.today_extremes.temp_in_min_time;
                        if (inMax && a.today_extremes.temp_in_max !== null && a.today_extremes.temp_in_max !== undefined) inMax.innerText = a.today_extremes.temp_in_max + '°C';
                        if (inMaxTime && a.today_extremes.temp_in_max_time) inMaxTime.innerText = a.today_extremes.temp_in_max_time;
                    }
                    if (a.yesterday_comparison) {
                        const yBadge = document.getElementById('yesterday_badge');
                        if (yBadge) {
                            yBadge.innerText = a.yesterday_comparison.text;
                            yBadge.className = 'delta-badge ' + (a.yesterday_comparison.diff_c > 0 ? 'warmer' : (a.yesterday_comparison.diff_c < 0 ? 'cooler' : 'neutral'));
                        }
                    }

                    // Scala Beaufort
                    if (a.beaufort) {
                        const bBadge = document.getElementById('beaufort_badge');
                        if (bBadge && a.beaufort.label) {
                            bBadge.innerText = a.beaufort.label + ' (F' + (a.beaufort.grade !== null && a.beaufort.grade !== undefined ? a.beaufort.grade : '0') + ')';
                        }
                    }

                    // Accumuli pioggia
                    if (a.rain_totals) {
                        const rWeek = document.getElementById('rain_week');
                        const rMonth = document.getElementById('rain_month');
                        if (rWeek) rWeek.innerText = a.rain_totals.week_rain_mm + ' mm';
                        if (rMonth) rMonth.innerText = a.rain_totals.month_rain_mm + ' mm';
                    }

                    // Effemeridi Sole & Luna
                    if (a.sun_ephemeris) {
                        const ep = a.sun_ephemeris;
                        const sRise = document.getElementById('ephem_sunrise');
                        const sRiseH = document.getElementById('sunrise_time');
                        const sSet = document.getElementById('ephem_sunset');
                        const sSetH = document.getElementById('sunset_time');
                        const sNoon = document.getElementById('ephem_noon');
                        const sNoonH = document.getElementById('solar_noon_time');
                        const sDur = document.getElementById('daylight_duration');
                        const sProg = document.getElementById('sun_arc_progress');
                        const sProgTxt = document.getElementById('sun_progress_pct_txt');
                        const sStatTxt = document.getElementById('sun_status_text');
                        const sStatTag = document.getElementById('sun_status_tag');
                        const orb = document.getElementById('celestial_orb');

                        if (sRise && ep.sunrise) sRise.innerText = ep.sunrise;
                        if (sRiseH && ep.sunrise) sRiseH.innerText = ep.sunrise;
                        if (sSet && ep.sunset) sSet.innerText = ep.sunset;
                        if (sSetH && ep.sunset) sSetH.innerText = ep.sunset;
                        if (sNoon && ep.solar_noon) sNoon.innerText = ep.solar_noon;
                        if (sNoonH && ep.solar_noon) sNoonH.innerText = ep.solar_noon;
                        if (sDur && ep.daylight_duration) sDur.innerText = ep.daylight_duration;
                        if (sProg && ep.sun_progress_pct !== undefined) sProg.style.width = ep.sun_progress_pct + '%';
                        if (sProgTxt && ep.sun_progress_pct !== undefined) sProgTxt.innerText = 'Progressione: ' + ep.sun_progress_pct + '%';
                        if (sStatTxt && ep.status_text) sStatTxt.innerText = ep.status_text;
                        if (sStatTag) {
                            sStatTag.className = 'sun-status-pill ' + (ep.is_daylight ? 'pill-daylight' : 'pill-night');
                        }
                        if (orb && ep.sun_progress_pct !== undefined) {
                            const p = Math.max(0, Math.min(100, Number(ep.sun_progress_pct)));
                            const t = p / 100;
                            const xPct = 5 + 90 * t;
                            const yBottomPct = 10 + 290 * t * (1 - t);
                            orb.style.left = xPct.toFixed(2) + '%';
                            orb.style.bottom = yBottomPct.toFixed(2) + '%';
                        }
                    }
                    // Grafico sole/luna: aggiorna posizioni attuali e linea "adesso"
                    if (a.sky_tracks) {
                        const st = a.sky_tracks;
                        const sunDot = document.getElementById('sky_sun_dot');
                        const moonDot = document.getElementById('sky_moon_dot');
                        const nowLine = document.getElementById('sky_now_line');
                        if (sunDot && st.sun_now) {
                            sunDot.setAttribute('cx', st.sun_now.x);
                            sunDot.setAttribute('cy', st.sun_now.y);
                            sunDot.classList.toggle('sky-hidden', !st.sun_now.visible);
                        }
                        if (moonDot && st.moon_now) {
                            moonDot.setAttribute('x', st.moon_now.x);
                            moonDot.setAttribute('y', st.moon_now.y);
                            moonDot.classList.toggle('sky-hidden', !st.moon_now.visible);
                        }
                        if (nowLine) {
                            nowLine.setAttribute('x1', st.now_x);
                            nowLine.setAttribute('x2', st.now_x);
                        }
                    }
                    if (a.moon_phase) {
                        const mIcon = document.getElementById('moon_icon');
                        const mPhase = document.getElementById('moon_name');
                        const mIllum = document.getElementById('moon_illum');
                        if (mIcon) mIcon.innerText = a.moon_phase.icon;
                        if (mPhase) mPhase.innerText = a.moon_phase.phase_name;
                        if (mIllum) mIllum.innerText = (a.moon_phase.illumination_pct || 0) + '%';
                    }


                    // Cross-Check Modello vs Stazione
                    if (a.cross_check && a.cross_check.available) {
                        const ccText = document.getElementById('cross_check_text');
                        const ccBadge = document.getElementById('cross_check_badge');
                        if (ccText) ccText.innerText = a.cross_check.text;
                        if (ccBadge) {
                            ccBadge.innerText = a.cross_check.status + ' (Δ ' + a.cross_check.delta_str + ')';
                            ccBadge.className = 'cross-check-badge ' + a.cross_check.badge_class;
                        }
                    }

                    // Elettrodomestici SmartThings
                    if (d.smartthings) {
                        updateSmartThingsUI(d.smartthings);
                    }

                    // Dati Salute & Attività Samsung Health
                    if (d.health) {
                        updateHealthUI(d.health);
                    }

                    // Dispositivi Smart Life (Tuya)
                    if (d.tuya) {
                        updateTuyaUI(d.tuya);
                    }

                    // Protezione Civile
                    if (d.civil_protection) {
                        updateCivilProtectionWidget(d.civil_protection);
                    }

                    // Pill Notte Tropicale
                    const tropPill = document.getElementById('hero_tropical_pill');
                    if (tropPill && a.today_extremes) {
                        if (a.today_extremes.temp_min !== null && a.today_extremes.temp_min >= 20.0) {
                            tropPill.style.display = 'inline-flex';
                            tropPill.innerText = `🌴 Notte Tropicale (Min: ${a.today_extremes.temp_min}°)`;
                        } else {
                            tropPill.style.display = 'none';
                        }
                    }

                    // Umidità Terreno WH51
                    if (a.soil_summary && a.soil_summary.has_sensors) {
                        const soilContainer = document.getElementById('soil_moisture_container');
                        if (soilContainer && a.soil_summary.channels) {
                            let soilHtml = '';
                            for (const [ch, info] of Object.entries(a.soil_summary.channels)) {
                                soilHtml += `<div class="item" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                                    <span>🌱 ${escapeHtml(info.name)}:</span>
                                    <div style="display: flex; align-items: center; gap: 8px;">
                                        <strong>${info.value}%</strong>
                                        <span class="badge ${info.badge_class}" style="font-size: 0.72rem; padding: 2px 6px;">${info.status_label}</span>
                                        <span style="font-size: 0.75rem; color: var(--text-dim);" title="Variazione 24h">${info.trend_icon} ${info.diff_24h > 0 ? '+' : ''}${info.diff_24h}%</span>
                                    </div>
                                </div>`;
                            }
                            soilContainer.innerHTML = soilHtml;
                        }
                    }

                    // Now Highlights (Cosa devi sapere adesso)
                    if (a.now_highlights && Array.isArray(a.now_highlights)) {
                        const nowContainer = document.getElementById('now_pills_container');
                        if (nowContainer) {
                            nowContainer.innerHTML = a.now_highlights.map(p => `
                                <div class="now-pill">
                                    <div class="now-pill-icon">${p.icon}</div>
                                    <div class="now-pill-content">
                                        <div class="now-pill-action">${p.action_text || 'INFO'}</div>
                                        <div class="now-pill-title">${p.title}</div>
                                        <div class="now-pill-sub">${p.subtitle}</div>
                                    </div>
                                </div>
                            `).join('');
                        }
                    }

                    // Rain Nowcasting
                    if (a.rain_nowcast) {
                        const nIcon = document.getElementById('nowcasting_icon');
                        const nHead = document.getElementById('nowcasting_headline');
                        const nDesc = document.getElementById('nowcasting_desc');
                        if (nIcon && a.rain_nowcast.icon) nIcon.innerText = a.rain_nowcast.icon;
                        if (nHead && a.rain_nowcast.headline) nHead.innerText = a.rain_nowcast.headline;
                        if (nDesc && a.rain_nowcast.desc) nDesc.innerText = a.rain_nowcast.desc;
                    }

                    // Qualità dell'Aria & Pollini CAMS
                    if (a.air_quality) {
                        const aqi = a.air_quality;
                        const aqiBadge = document.getElementById('aqi_badge');
                        if (aqiBadge && aqi.eaqi) {
                            aqiBadge.className = 'aqi-summary-badge ' + (aqi.eaqi.badge_class || 'badge-success');
                            aqiBadge.innerText = (aqi.eaqi.icon || '🟢') + ' ' + (aqi.eaqi.label || 'Buona');
                        }
                        if (aqi.pollutants) {
                            const p25 = document.getElementById('pm25_val');
                            const p10 = document.getElementById('pm10_val');
                            const no2 = document.getElementById('no2_val');
                            const o3 = document.getElementById('o3_val');
                            if (p25 && aqi.pollutants.pm2_5) p25.innerHTML = aqi.pollutants.pm2_5.val + ' <span style="font-size: 0.65rem; font-weight: normal; color: var(--text-dim);">µg/m³</span>';
                            if (p10 && aqi.pollutants.pm10) p10.innerHTML = aqi.pollutants.pm10.val + ' <span style="font-size: 0.65rem; font-weight: normal; color: var(--text-dim);">µg/m³</span>';
                            if (no2 && aqi.pollutants.no2) no2.innerHTML = aqi.pollutants.no2.val + ' <span style="font-size: 0.65rem; font-weight: normal; color: var(--text-dim);">µg/m³</span>';
                            if (o3 && aqi.pollutants.o3) o3.innerHTML = aqi.pollutants.o3.val + ' <span style="font-size: 0.65rem; font-weight: normal; color: var(--text-dim);">µg/m³</span>';
                        }
                        const aqiAdv = document.getElementById('aqi_advice_text');
                        if (aqiAdv && aqi.window_advice) aqiAdv.innerText = aqi.window_advice;
                    }

                    // Solar Forecast
                    if (a.solar_forecast) {
                        const sf = a.solar_forecast;
                        const sKwh = document.getElementById('solar_fc_kwh');
                        const b100 = document.getElementById('battery_100_est');
                        const appWin = document.getElementById('appliances_window_est');
                        const surp = document.getElementById('surplus_fc_kwh');
                        if (sKwh && sf.tomorrow_range_str) sKwh.innerText = sf.tomorrow_range_str;
                        if (b100 && sf.battery_100_est) b100.innerText = sf.battery_100_est;
                        if (appWin && sf.best_appliances_window) appWin.innerText = sf.best_appliances_window;
                        if (surp && sf.est_surplus_kwh !== undefined) surp.innerHTML = '+' + sf.est_surplus_kwh + ' <span style="font-size: 0.9rem;">kWh</span>';
                    }
                }
            })
            .catch(() => {});
    }


    // Polling energetico Aton Green Storage
    function updateEnergyLive() {
        if (document.hidden) return;
        fetch('/api/energy/latest')
            .then(r => r.json())
            .then(res => {
                if (!res || !res.enabled) return;
                const d = res.data;
                if (!d) return;

                // Aggiorna badge stato impianto
                const statusText = document.getElementById('energy_status_text');
                if (statusText) {
                    statusText.innerText = res.connected ? '🟢 Impianto Attivo' : '🟡 In attesa dati Aton';
                }

                const tsEl = document.getElementById('energy_ts');
                if (tsEl && d.data_aton) {
                    tsEl.innerText = d.data_aton;
                }

                // 1. Solare
                const pSolareEl = document.getElementById('p_solare_val');
                if (pSolareEl && d.p_solare !== undefined) {
                    pSolareEl.innerHTML = `${Math.round(d.p_solare)} <span class="unit">W</span>`;
                }

                // Aggiorna badge sul Tab Energia
                const tabBadgeEnergy = document.getElementById('tab_badge_energy');
                if (tabBadgeEnergy) {
                    if (d.p_solare !== undefined && d.p_solare > 50) {
                        tabBadgeEnergy.innerText = `${Math.round(d.p_solare)} W`;
                        tabBadgeEnergy.classList.add('badge-highlight');
                    } else if (d.soc !== undefined) {
                        tabBadgeEnergy.innerText = `🔋 ${Math.round(d.soc)}%`;
                        tabBadgeEnergy.classList.remove('badge-highlight');
                    }
                }

                const solSub = document.getElementById('solar_today_sub');
                if (solSub && d.solar_today_kwh !== undefined) {
                    solSub.innerHTML = `Oggi: <strong>${d.solar_today_kwh} kWh</strong>`;
                }

                // 2. Batteria
                const pBattEl = document.getElementById('p_batteria_val');
                const pctBadge = document.getElementById('battery_pct_badge');
                const barFill = document.getElementById('battery_bar_fill');
                const battIcon = document.getElementById('battery_icon');
                const battSub = document.getElementById('battery_temp_sub');

                if (pctBadge && d.soc !== undefined) {
                    pctBadge.innerText = Math.round(d.soc) + '%';
                    if (barFill) barFill.style.width = Math.min(100, Math.max(0, d.soc)) + '%';
                    
                    if (d.soc < 20) {
                        pctBadge.style.color = '#f87171';
                        pctBadge.style.borderColor = 'rgba(248, 113, 113, 0.4)';
                        if (barFill) barFill.style.background = '#f87171';
                    } else if (d.soc < 50) {
                        pctBadge.style.color = '#fbbf24';
                        pctBadge.style.borderColor = 'rgba(251, 191, 36, 0.4)';
                        if (barFill) barFill.style.background = '#fbbf24';
                    } else {
                        pctBadge.style.color = '#4ade80';
                        pctBadge.style.borderColor = 'rgba(34, 197, 94, 0.4)';
                        if (barFill) barFill.style.background = 'linear-gradient(90deg, #22c55e, #4ade80)';
                    }
                }

                if (pBattEl && d.p_batteria !== undefined) {
                    if (d.p_batteria > 0) {
                        pBattEl.innerHTML = `+${Math.round(d.p_batteria)} <span class="unit">W (In Scarica)</span>`;
                        if (battIcon) battIcon.innerText = '🔋⚡';
                    } else if (d.p_batteria < 0) {
                        pBattEl.innerHTML = `-${Math.round(Math.abs(d.p_batteria))} <span class="unit">W (In Carica)</span>`;
                        if (battIcon) battIcon.innerText = '⚡🔋';
                    } else {
                        pBattEl.innerHTML = `0 <span class="unit">W (Standby)</span>`;
                        if (battIcon) battIcon.innerText = '🔋';
                    }
                }

                if (battSub && (d.vb !== undefined || d.temp_battery !== undefined)) {
                    battSub.innerText = `Tensione: ${d.vb || '--'}V • Temp: ${d.temp_battery || '--'}°C`;
                }

                // 3. Consumo Casa
                const pUtenzeEl = document.getElementById('p_utenze_val');
                if (pUtenzeEl && d.p_utenze !== undefined) {
                    pUtenzeEl.innerHTML = `${Math.round(d.p_utenze)} <span class="unit">W</span>`;
                }
                const pUtenzeMain = document.getElementById('p_utenze_main_val');
                if (pUtenzeMain && d.p_utenze !== undefined) {
                    pUtenzeMain.innerText = Math.round(d.p_utenze);
                }
                const pSolareQuick = document.getElementById('p_solare_quick_val');
                if (pSolareQuick && d.p_solare !== undefined) {
                    pSolareQuick.innerText = `${Math.round(d.p_solare)} W`;
                }
                const pBattPctQuick = document.getElementById('battery_pct_quick_val');
                if (pBattPctQuick && d.soc !== undefined) {
                    pBattPctQuick.innerText = `${Math.round(d.soc)}%`;
                }
                const pReteQuick = document.getElementById('p_rete_quick_val');
                if (pReteQuick && d.p_rete !== undefined) {
                    const w = Math.round(d.p_rete_in || d.p_rete || 0);
                    pReteQuick.innerText = `${w} W`;
                }

                // 4. Rete Elettrica
                const pReteEl = document.getElementById('p_rete_val');
                if (pReteEl && d.p_rete !== undefined) {
                    if (d.p_rete_in > 0 || d.p_rete > 0) {
                        const w = Math.round(d.p_rete_in || d.p_rete);
                        pReteEl.innerHTML = `Prelevati: ${w} <span class="unit">W</span>`;
                    } else if (d.p_rete_out > 0) {
                        pReteEl.innerHTML = `Immessa: ${Math.round(d.p_rete_out)} <span class="unit">W</span>`;
                    } else {
                        pReteEl.innerHTML = `0 <span class="unit">W (Autosufficiente)</span>`;
                    }
                }

                // 5. Stringhe e AC
                const s1El = document.getElementById('string1_val');
                if (s1El && (d.string1_v !== undefined || d.string1_i !== undefined)) {
                    s1El.innerText = `${d.string1_v || '--'}V / ${d.string1_i || '--'}A`;
                }
                const s2El = document.getElementById('string2_val');
                if (s2El && (d.string2_v !== undefined || d.string2_i !== undefined)) {
                    s2El.innerText = `${d.string2_v || '--'}V / ${d.string2_i || '--'}A`;
                }
                const gridAcEl = document.getElementById('grid_ac_val');
                if (gridAcEl && (d.grid_v !== undefined || d.grid_hz !== undefined)) {
                    gridAcEl.innerText = `${d.grid_v || '240'}V • ${d.grid_hz || '50.0'}Hz`;
                }
            })
            .catch(() => {});

        // Summary stats
        fetch('/api/energy/summary')
            .then(r => r.json())
            .then(s => {
                if (!s) return;
                const autEl = document.getElementById('autarky_val');
                if (autEl && s.autarky_pct !== undefined) autEl.innerText = s.autarky_pct + '%';
                const autQuick = document.getElementById('autarky_quick_val');
                if (autQuick && s.autarky_pct !== undefined) autQuick.innerText = s.autarky_pct + '%';

                const selfEl = document.getElementById('self_cons_val');
                if (selfEl && s.self_consumption_pct !== undefined) selfEl.innerText = s.self_consumption_pct + '%';

                const hSub = document.getElementById('house_today_sub');
                if (hSub && s.total_house_kwh !== undefined) {
                    hSub.innerHTML = `Consumo integrato: <strong>${s.total_house_kwh} kWh</strong>`;
                }

                const gSub = document.getElementById('grid_status_sub');
                if (gSub && s.bought_today_kwh !== undefined) {
                    gSub.innerHTML = `Acquistata oggi: <strong>${s.bought_today_kwh} kWh</strong>`;
                }

                // Aggiorna anche la scheda consumi integrata nella dashboard
                const dashBreakdownSection = document.getElementById('dash_consumption_breakdown_section');
                // solo se la sezione è effettivamente visibile (tab Energia attivo)
                if (dashBreakdownSection && dashBreakdownSection.offsetParent !== null && typeof fetchAndRenderDashboardBreakdown === 'function') {
                    fetchAndRenderDashboardBreakdown(false);
                }
            })
            .catch(() => {});
    }

    // Registra hook globale per risvegliare istantaneamente i controller su visibilitychange
    window.triggerDashboardLiveRefresh = function() {
        update();
        updateEnergyLive();
        updateClimateLive();
    };

    // Avvia aggiornamenti periodici
    setInterval(update, 5000);
    setInterval(updateEnergyLive, 8000);
    setInterval(updateClimateLive, 10000);
    setInterval(updateHealthLive, 25000);
    updateEnergyLive();
    updateClimateLive();
    updateHealthLive();
}

// ==========================================
// Gestione Climatizzazione Smart LG ThinQ
// ==========================================

function updateClimateLive() {
    if (document.hidden) return;
    fetch('/api/thinq/devices')
        .then(r => r.json())
        .then(res => {
            if (!res) return;
            const statusText = document.getElementById('climate_status_text');
            if (statusText) {
                statusText.innerText = res.connected ? '🟢 LG ThinQ Connesso' : '🟡 In attesa LG ThinQ';
            }
            if (res.devices && Array.isArray(res.devices)) {
                res.devices.forEach(dev => {
                    if (dev.device_type === 'DEVICE_AIR_CONDITIONER') {
                        updateSingleACUI(dev);
                    }
                });
            }
        })
        .catch(() => {});
}

function updateSingleACUI(dev) {
    const id = dev.device_id;
    const card = document.getElementById(`climate_card_${id}`);
    if (card) {
        if (dev.is_on) {
            card.classList.add('is-on');
            card.classList.remove('is-off');
        } else {
            card.classList.add('is-off');
            card.classList.remove('is-on');
        }
    }

    // Power button
    const pwrBtn = document.getElementById(`pwr_btn_${id}`);
    if (pwrBtn) {
        if (dev.is_on) {
            pwrBtn.className = 'climate-power-btn btn-on';
            pwrBtn.innerHTML = `<span class="pwr-icon"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M12 2.5v9"/><path d="M18.36 6.64a9 9 0 1 1-12.73 0"/></svg></span> <span class="pwr-text">ACCESO</span>`;
            pwrBtn.setAttribute('onclick', `toggleThinQPower('${id}', false)`);
        } else {
            pwrBtn.className = 'climate-power-btn btn-off';
            pwrBtn.innerHTML = `<span class="pwr-icon"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M12 2.5v9"/><path d="M18.36 6.64a9 9 0 1 1-12.73 0"/></svg></span> <span class="pwr-text">SPENTO</span>`;
            pwrBtn.setAttribute('onclick', `toggleThinQPower('${id}', true)`);
        }
    }

    // Current Temp
    const currEl = document.getElementById(`curr_temp_${id}`);
    if (currEl && dev.current_temp !== undefined && dev.current_temp !== null) {
        currEl.innerText = `${dev.current_temp}°C`;
    }
    const currMiniEl = document.getElementById(`curr_temp_mini_${id}`);
    if (currMiniEl && dev.current_temp !== undefined && dev.current_temp !== null) {
        currMiniEl.innerText = `${dev.current_temp}°C`;
    }

    // Target Temp
    const targetEl = document.getElementById(`target_temp_${id}`);
    if (targetEl && dev.target_temp !== undefined && dev.target_temp !== null) {
        targetEl.innerText = `${dev.target_temp}°C`;
    }

    // Mode chips
    if (card && dev.mode) {
        const chips = card.querySelectorAll('.mode-chip');
        chips.forEach(chip => {
            chip.className = 'mode-chip';
            const txt = chip.innerText.toLowerCase();
            if (dev.mode === 'COOL' && txt.includes('cool')) chip.classList.add('active-cool');
            if (dev.mode === 'HEAT' && txt.includes('heat')) chip.classList.add('active-heat');
            if (dev.mode === 'DRY' && txt.includes('dry')) chip.classList.add('active-dry');
            if (dev.mode === 'FAN' && txt.includes('fan')) chip.classList.add('active-fan');
            if (dev.mode === 'AUTO' && txt.includes('auto')) chip.classList.add('active-auto');
        });
    }

    // Fan pills
    if (card && dev.fan_speed) {
        const pills = card.querySelectorAll('.climate-fan-group .climate-ctrl-pill');
        pills.forEach(pill => {
            pill.classList.remove('active');
            const txt = pill.innerText.toUpperCase();
            if (dev.fan_speed === 'AUTO' && txt === 'AUTO') pill.classList.add('active');
            if (dev.fan_speed === 'LOW' && (txt === 'MIN' || txt === 'LOW')) pill.classList.add('active');
            if (dev.fan_speed === 'MID' && (txt === 'MED' || txt === 'MID')) pill.classList.add('active');
            if (dev.fan_speed === 'HIGH' && (txt === 'MAX' || txt === 'HIGH')) pill.classList.add('active');
        });
    }

    // Swing switch
    if (card) {
        const swingBtn = card.querySelector('.climate-switches .climate-ctrl-pill');
        if (swingBtn) {
            if (dev.rotate_up_down) {
                swingBtn.classList.add('active');
                swingBtn.setAttribute('onclick', `toggleThinQSwing('${id}', false)`);
            } else {
                swingBtn.classList.remove('active');
                swingBtn.setAttribute('onclick', `toggleThinQSwing('${id}', true)`);
            }
        }
    }
}

async function sendThinQCommand(deviceId, command) {
    try {
        const res = await fetch(`/api/thinq/device/${deviceId}/control`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(command)
        });
        const data = await res.json();
        if (data.status === 'success') {
            setTimeout(updateClimateLive, 1000);
        }
        return data;
    } catch (e) {
        console.error('Errore invio comando LG ThinQ:', e);
    }
}

function toggleThinQPower(deviceId, targetPower) {
    const btn = document.getElementById(`pwr_btn_${deviceId}`);
    if (btn) {
        btn.innerHTML = `<span class="pwr-icon">⏳</span> <span class="pwr-text">INVIO...</span>`;
    }
    sendThinQCommand(deviceId, { power: targetPower });
}

function changeThinQTemp(deviceId, delta) {
    const targetEl = document.getElementById(`target_temp_${deviceId}`);
    if (!targetEl) return;
    let curr = parseFloat(targetEl.innerText);
    if (isNaN(curr)) curr = 26.0;
    let newTemp = Math.min(30.0, Math.max(18.0, curr + delta));
    targetEl.innerText = newTemp.toFixed(1) + '°C';
    sendThinQCommand(deviceId, { target_temp: newTemp });
}

function setThinQMode(deviceId, mode) {
    sendThinQCommand(deviceId, { mode: mode });
}

function setThinQFan(deviceId, speed) {
    sendThinQCommand(deviceId, { fan_speed: speed });
}

function toggleThinQSwing(deviceId, swingState) {
    sendThinQCommand(deviceId, { rotate_up_down: swingState });
}

function syncThinQDevices() {
    const btn = document.getElementById('climate_sync_btn');
    if (btn) {
        btn.innerHTML = `<span class="pulse-dot"></span> <span>⏳ Sincronizzazione...</span>`;
    }
    fetch('/api/thinq/sync', { method: 'POST' })
        .then(r => r.json())
        .then(() => {
            updateClimateLive();
        })
        .finally(() => {
            setTimeout(updateClimateLive, 1000);
        });
}


// ==========================================
// Gestione Notifiche Push PWA (Web Push VAPID)
// ==========================================

function urlBase64ToUint8Array(base64String) {
    const padding = '='.repeat((4 - base64String.length % 4) % 4);
    const base64 = (base64String + padding)
        .replace(/\-/g, '+')
        .replace(/_/g, '/');

    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);

    for (let i = 0; i < rawData.length; ++i) {
        outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
}

async function getServiceWorkerRegistration() {
    if (!('serviceWorker' in navigator)) return null;
    try {
        // Disattiva eventuali vecchie registrazioni limitate a /static/
        const oldReg = await navigator.serviceWorker.getRegistration('/static/');
        if (oldReg) {
            await oldReg.unregister();
        }
        let reg = await navigator.serviceWorker.getRegistration('/');
        if (!reg) {
            reg = await navigator.serviceWorker.register('/sw.js', { scope: '/' });
        }
        await navigator.serviceWorker.ready;
        return reg;
    } catch (e) {
        console.warn('Errore registrazione Service Worker:', e);
        return null;
    }
}

async function checkPushSubscriptionStatus() {
    const btn = document.getElementById('btn-push-toggle');
    const statusText = document.getElementById('push-status-text');
    const badge = document.getElementById('push-status-badge');

    if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
        if (statusText) statusText.innerText = 'Notifiche Push non supportate in questa vista del browser. Su iPhone (iOS 16.4+): tocca il tasto Condividi e scegli "Aggiungi alla schermata Home", poi apri la Web App.';
        if (btn) btn.style.display = 'none';
        if (badge) {
            badge.className = 'status-pill badge-offline';
            badge.innerText = 'Non supportato';
        }
        return;
    }

    try {
        const reg = await getServiceWorkerRegistration();
        if (!reg) {
            // Service Worker non registrabile (browser integrato, modalità privata, HTTP non sicuro):
            // non lasciare la UI bloccata su "Verifica in corso…"
            if (statusText) statusText.innerText = "Impossibile attivare il Service Worker in questo browser. Apri l'app installata (PWA) o un browser standard via HTTPS per ricevere le notifiche push.";
            if (btn) btn.style.display = 'none';
            if (badge) {
                badge.className = 'status-pill badge-offline';
                badge.innerText = 'Non disponibile';
            }
            return;
        }

        const sub = await reg.pushManager.getSubscription();

        if (sub && Notification.permission === 'granted') {
            // Ri-sincronizza la sottoscrizione col server (es. dopo reset DB o rotazione endpoint):
            // la UI non deve dire "attive" se il server non sa dove inviare.
            const subJson = sub.toJSON();
            fetch('/api/push/subscribe', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ endpoint: sub.endpoint, keys: subJson.keys })
            }).catch(() => {});
            if (statusText) statusText.innerText = '✅ Notifiche PWA attive e sincronizzate! Questo dispositivo riceverà tutti gli avvisi meteo in tempo reale anche ad applicazione chiusa.';
            if (badge) {
                badge.className = 'status-pill badge-live';
                badge.innerText = 'Notifiche Attive 🟢';
            }
            if (btn) {
                btn.className = 'btn btn-outline';
                btn.style.display = 'inline-block';
                btn.innerText = '🔕 Disattiva Notifiche su questo Dispositivo';
                btn.onclick = unsubscribeFromPush;
            }
        } else {
            if (statusText) statusText.innerText = 'Abilita le notifiche native per ricevere allarmi istantanei (fulmini, burrasche, gelate, nubifragi, record e buongiorno meteo).';
            if (badge) {
                badge.className = 'status-pill badge-waiting';
                badge.innerText = 'Non Attive ⚪';
            }
            if (btn) {
                btn.className = 'btn btn-primary';
                btn.style.display = 'inline-block';
                btn.innerText = '🔔 Attiva Notifiche Push PWA';
                btn.onclick = subscribeToPush;
            }
        }
    } catch (e) {
        console.error('Errore verifica stato push:', e);
    }
}

async function subscribeToPush() {
    const btn = document.getElementById('btn-push-toggle');
    if (btn) {
        btn.disabled = true;
        btn.innerText = '⏳ Richiesta permesso in corso...';
    }

    try {
        const permission = await Notification.requestPermission();
        if (permission !== 'granted') {
            alert('Permesso notifiche non concesso. Per riceverle, autorizza le notifiche nelle impostazioni del browser/dispositivo.');
            checkPushSubscriptionStatus();
            return;
        }

        const vapidRes = await fetch('/api/push/vapid-public-key');
        const vapidData = await vapidRes.json();
        if (!vapidData.public_key) {
            throw new Error('Chiave VAPID non disponibile dal server.');
        }

        const reg = await getServiceWorkerRegistration();
        if (!reg) throw new Error('Service Worker non pronto.');

        // Rimuovi eventuale sottoscrizione precedente obsoleta per garantire chiave VAPID aggiornata
        const existingSub = await reg.pushManager.getSubscription();
        if (existingSub) {
            await existingSub.unsubscribe().catch(() => {});
        }

        const sub = await reg.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: urlBase64ToUint8Array(vapidData.public_key)
        });

        const subJson = sub.toJSON();
        const res = await fetch('/api/push/subscribe', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                endpoint: sub.endpoint,
                keys: subJson.keys
            })
        });

        if (res.ok) {
            // Mostra notifica di benvenuto
            if (Notification.permission === 'granted') {
                reg.showNotification('🏠 Domus: notifiche attive', {
                    body: 'Le notifiche push sono state collegate con successo alla tua stazione meteo!',
                    icon: '/static/icons/icon.svg',
                    tag: 'welcome-alert'
                }).catch(() => {});
            }
            alert('🎉 Notifiche Push PWA collegate con successo a questo dispositivo!');
        } else {
            // Evita lo stato incoerente "attive" lato browser ma sconosciute al server
            await sub.unsubscribe().catch(() => {});
            alert('Errore durante la registrazione sul server.');
        }
    } catch (err) {
        console.error('Errore iscrizione push:', err);
        alert('Errore durante l\'attivazione: ' + err.message);
    } finally {
        if (btn) btn.disabled = false;
        checkPushSubscriptionStatus();
    }
}

async function unsubscribeFromPush() {
    const btn = document.getElementById('btn-push-toggle');
    if (btn) {
        btn.disabled = true;
        btn.innerText = '⏳ Disattivazione...';
    }

    try {
        const reg = await getServiceWorkerRegistration();
        if (reg) {
            const sub = await reg.pushManager.getSubscription();
            if (sub) {
                await fetch('/api/push/unsubscribe', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ endpoint: sub.endpoint })
                }).catch(() => {});
                await sub.unsubscribe();
            }
        }
        alert('Notifiche disattivate per questo dispositivo.');
    } catch (err) {
        console.error('Errore disiscrizione push:', err);
    } finally {
        if (btn) btn.disabled = false;
        checkPushSubscriptionStatus();
    }
}

async function testPushNotification() {
    const btn = document.getElementById('btn-test-alert');
    if (btn) {
        btn.disabled = true;
        btn.innerText = '⏳ Invio test in corso...';
    }

    try {
        const res = await fetch('/api/test-alert', { method: 'POST' });
        const data = await res.json();
        
        let msg = `🚀 Notifica inviata con successo!\n• Dispositivi PWA registrati: ${data.devices_notified || 0}`;
        if (data.ntfy_topic) {
            msg += `\n• Canale ntfy: '${data.ntfy_topic}'`;
        }
        if (data.devices_notified === 0) {
            msg += `\n\n💡 Suggerimento: Per ricevere le notifiche direttamente su questo smartphone o PC, tocca prima "Attiva Notifiche Push PWA"!`;
        }
        alert(msg);
    } catch (e) {
        alert('Errore invio notifica di test: ' + e.message);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerText = '🚀 Invia Notifica di Test';
        }
    }
}

async function testCivilProtectionAlert() {
    try {
        const res = await fetch('/api/test-alert?alert_type=civil_protection', { method: 'POST' });
        const data = await res.json();
        let msg = `🛡️ Notifica Protezione Civile di prova inviata!\n• Dispositivi PWA registrati: ${data.devices_notified || 0}`;
        if (data.ntfy_topic) {
            msg += `\n• Canale ntfy: '${data.ntfy_topic}'`;
        }
        alert(msg);
    } catch (e) {
        alert('Errore invio notifica Protezione Civile: ' + e.message);
    }
}

async function sendTestDailyDigest() {
    try {
        const res = await fetch('/api/daily-digest/send', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'sent') {
            alert('☕ Notifica Buongiorno Meteo inviata con successo!');
        } else {
            alert(`Stato invio: ${data.status || 'OK'}`);
        }
    } catch (e) {
        alert('Errore invio Buongiorno Meteo: ' + e.message);
    }
}


// Ascolta messaggi Push in foreground dal Service Worker
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.addEventListener('message', (event) => {
        if (event.data && event.data.type === 'PUSH_RECEIVED') {
            console.log('Push ricevuto in foreground:', event.data);
            if (typeof event.data.unread_count === 'number') {
                updateBadgeElements(event.data.unread_count);
            } else {
                refreshAlertBadges();
            }
        }
    });
}

// Sincronizzazione Badge Allerte (Mobile Tab & Desktop Navbar & PWA Icon Badge)
async function refreshAlertBadges() {
    if (document.hidden) return;
    try {
        const res = await fetch('/api/alerts/unread-count');
        if (!res.ok) return;
        const data = await res.json();
        const count = (data && typeof data.unread_count === 'number') ? data.unread_count : 0;
        updateBadgeElements(count);
    } catch (e) {
        // fail silently
    }
}

function updateBadgeElements(count) {
    const safeCount = Math.max(0, parseInt(count, 10) || 0);
    const mobBadge = document.getElementById('mobile-alert-badge');
    const deskBadge = document.getElementById('desktop-alert-badge');
    const unreadHeaderBadge = document.getElementById('unread-count-badge');
    const unreadFilterCount = document.getElementById('unread-filter-count');
    const unreadStatusPill = document.getElementById('unread-status-pill');

    if (mobBadge) {
        if (safeCount > 0) {
            mobBadge.innerText = safeCount > 99 ? '99+' : safeCount;
            mobBadge.style.display = 'block';
        } else {
            mobBadge.innerText = '0';
            mobBadge.style.display = 'none';
        }
    }
    if (deskBadge) {
        if (safeCount > 0) {
            deskBadge.innerText = safeCount > 99 ? '99+' : safeCount;
            deskBadge.style.display = 'inline-block';
        } else {
            deskBadge.innerText = '0';
            deskBadge.style.display = 'none';
        }
    }
    if (unreadHeaderBadge) {
        unreadHeaderBadge.innerText = safeCount;
    }
    if (unreadFilterCount) {
        unreadFilterCount.innerText = safeCount;
    }
    if (unreadStatusPill) {
        if (safeCount > 0) {
            unreadStatusPill.className = 'status-pill badge-warning';
            unreadStatusPill.innerHTML = `<span id="unread-count-badge">${safeCount}</span> da leggere`;
        } else {
            unreadStatusPill.className = 'status-pill badge-live';
            unreadStatusPill.innerHTML = 'Nessuna da leggere';
        }
    }
    const kpiUnreadVal = document.getElementById('kpi-unread-val');
    const kpiUnreadSub = document.getElementById('kpi-unread-sub');
    if (kpiUnreadVal) {
        kpiUnreadVal.innerText = safeCount;
        kpiUnreadVal.style.color = safeCount > 0 ? '#f59e0b' : '#10b981';
    }
    if (kpiUnreadSub) {
        kpiUnreadSub.innerText = safeCount > 0 ? 'Richiedono attenzione' : 'Tutte lette ✨';
    }

    // App Badging API su PWA installata (iOS 16.4+ / Android / Chrome Desktop)
    if (safeCount > 0) {
        if ('setAppBadge' in navigator) {
            navigator.setAppBadge(safeCount).catch(() => {});
        }
    } else {
        if ('clearAppBadge' in navigator) {
            navigator.clearAppBadge().catch(() => {});
        }
        if ('setAppBadge' in navigator) {
            navigator.setAppBadge(0).catch(() => {});
        }
    }

    // Comunica al Service Worker lo stato aggiornato del badge
    if ('serviceWorker' in navigator && navigator.serviceWorker.controller) {
        navigator.serviceWorker.controller.postMessage({
            type: safeCount > 0 ? 'SET_BADGE' : 'CLEAR_BADGE',
            count: safeCount
        });
    }
}

async function markAlertAsRead(alertId) {
    const item = document.getElementById(`alert-item-${alertId}`);
    try {
        const res = await fetch(`/api/alerts/${alertId}/read`, { 
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        });
        if (res.ok) {
            const data = await res.json();
            if (item) {
                item.classList.remove('unread');
                item.setAttribute('data-unread', '0');
                const btnRead = item.querySelector('.btn-mark-read');
                if (btnRead) {
                    btnRead.outerHTML = `<span class="badge-tag read-status-tag" style="background: rgba(16, 185, 129, 0.15); color: #10b981; font-size: 0.75rem;">✓ Letta</span>`;
                }
                const unreadDot = item.querySelector('.unread-dot');
                if (unreadDot) unreadDot.remove();
            }
            const count = typeof data.unread_count === 'number' ? data.unread_count : 0;
            updateBadgeElements(count);
            if (count === 0) {
                document.querySelectorAll('.kpi-warning-glow').forEach(el => el.classList.remove('kpi-warning-glow'));
            }
        } else {
            console.error('Errore risposta server segna letta:', res.status);
        }
    } catch (err) {
        console.error('Errore segna notifica come letta:', err);
    }
}

async function markAllAlertsAsRead() {
    const btn = document.getElementById('btn-mark-all-read');
    if (btn) {
        btn.disabled = true;
        btn.innerText = '⏳ Aggiornamento...';
    }
    try {
        const res = await fetch('/api/alerts/mark-all-read', { 
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        });
        if (res.ok) {
            const items = document.querySelectorAll('.notification-item');
            items.forEach(item => {
                item.classList.remove('unread');
                item.setAttribute('data-unread', '0');
                const btnRead = item.querySelector('.btn-mark-read');
                if (btnRead) {
                    btnRead.outerHTML = `<span class="badge-tag read-status-tag" style="background: rgba(16, 185, 129, 0.15); color: #10b981; font-size: 0.75rem;">✓ Letta</span>`;
                }
                const unreadDot = item.querySelector('.unread-dot');
                if (unreadDot) unreadDot.remove();
            });
            updateBadgeElements(0);
            document.querySelectorAll('.kpi-warning-glow').forEach(el => el.classList.remove('kpi-warning-glow'));
            
            if (typeof applyCombinedFilters === 'function') {
                applyCombinedFilters();
            } else {
                const btnUnread = document.getElementById('filter-btn-unread');
                if (btnUnread && btnUnread.classList.contains('active') && typeof filterAlerts === 'function') {
                    filterAlerts('unread');
                }
            }
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = '✓ Tutte lette';
            }
        } else {
            console.error('Errore risposta server:', res.status);
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = '❌ Errore (HTTP ' + res.status + ')';
                setTimeout(() => { btn.innerHTML = '✓ Segna tutte come lette'; }, 3000);
            }
        }
    } catch (err) {
        console.error('Errore durante la marcatura di tutte le notifiche:', err);
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = '❌ Errore';
            setTimeout(() => { btn.innerHTML = '✓ Segna tutte come lette'; }, 3000);
        }
    }
}

async function deleteAlertItem(alertId) {
    if (!confirm('Vuoi eliminare questa notifica dal registro?')) return;
    const item = document.getElementById(`alert-item-${alertId}`);
    try {
        const res = await fetch(`/api/alerts/${alertId}`, { method: 'DELETE' });
        if (res.ok) {
            const data = await res.json();
            if (item) item.remove();
            if (typeof data.unread_count === 'number') {
                updateBadgeElements(data.unread_count);
            }
            const totalBadge = document.getElementById('total-count-badge');
            if (totalBadge) {
                const cur = parseInt(totalBadge.innerText, 10) || 0;
                totalBadge.innerText = Math.max(0, cur - 1);
            }
            const remaining = document.querySelectorAll('.notification-item');
            if (remaining.length === 0) {
                const list = document.getElementById('notifications-list-container');
                if (list) {
                    list.innerHTML = `<div class="card" style="text-align: center; padding: 2.5rem 1rem; color: var(--text-dim);"><p style="font-size: 1.1rem; margin-bottom: 0.5rem;">✨ Nessuna notifica presente</p><p style="font-size: 0.85rem;">Il registro notifiche è vuoto.</p></div>`;
                }
            }
        }
    } catch (err) {
        console.error('Errore eliminazione notifica:', err);
    }
}

async function clearAllAlerts() {
    if (!confirm('Sei sicuro di voler svuotare l\'intero registro delle notifiche?')) return;
    try {
        const res = await fetch('/api/alerts/clear-all', { method: 'POST' });
        if (res.ok) {
            const list = document.getElementById('notifications-list-container');
            if (list) {
                list.innerHTML = `<div class="card" style="text-align: center; padding: 2.5rem 1rem; color: var(--text-dim);"><p style="font-size: 1.1rem; margin-bottom: 0.5rem;">✨ Nessuna notifica presente</p><p style="font-size: 0.85rem;">Il registro notifiche è vuoto.</p></div>`;
            }
            updateBadgeElements(0);
            const totalBadge = document.getElementById('total-count-badge');
            if (totalBadge) totalBadge.innerText = '0';
        }
    } catch (err) {
        console.error('Errore svuotamento registro:', err);
    }
}

function filterAlerts(mode) {
    const btnAll = document.getElementById('filter-btn-all');
    const btnUnread = document.getElementById('filter-btn-unread');
    const items = document.querySelectorAll('.notification-item');

    if (mode === 'unread') {
        if (btnUnread) btnUnread.classList.add('active');
        if (btnAll) btnAll.classList.remove('active');
        items.forEach(it => {
            if (it.getAttribute('data-unread') === '1') {
                it.style.display = 'flex';
            } else {
                it.style.display = 'none';
            }
        });
    } else {
        if (btnAll) btnAll.classList.add('active');
        if (btnUnread) btnUnread.classList.remove('active');
        items.forEach(it => {
            it.style.display = 'flex';
        });
    }
}

// Inizializza automaticamente lo stato Push e Badge al caricamento
document.addEventListener('DOMContentLoaded', () => {
    if (document.getElementById('btn-push-toggle')) {
        checkPushSubscriptionStatus();
    }
    refreshAlertBadges();
    // Aggiornamento periodico badge notifiche (ogni 20s)
    setInterval(refreshAlertBadges, 20000);
});

// Sincronizza badge e controller quando l'utente torna sull'app/scheda
document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') {
        refreshAlertBadges();
        if (typeof window.triggerDashboardLiveRefresh === 'function') {
            window.triggerDashboardLiveRefresh();
        }
    }
});

/* ==========================================================================
   SAMSUNG SMARTTHINGS CLIENT CONTROLLERS & LIVE POLLING
   ========================================================================== */
function updateSmartThingsUI(st) {
    if (!st || !st.enabled) return;

    // Presenza
    if (st.presence) {
        const presBadge = document.getElementById('presence_status_badge');
        const presText = document.getElementById('presence_status_text');
        const devName = st.presence.device_name || 'S26 Ultra';
        if (presText) presText.innerText = `Vincenzo (${devName}): ` + st.presence.presence_label;
        if (presBadge) {
            presBadge.className = 'presence-badge ' + (st.presence.is_present ? 'badge-present' : 'badge-away');
        }
    }


    // Banner Sinergia Solare
    if (st.solar_synergy) {
        const solMsg = document.getElementById('st_solar_message');
        if (solMsg && st.solar_synergy.solar_message) {
            solMsg.innerText = st.solar_synergy.solar_message;
        }
    }

    // Lavatrice
    if (st.washer) {
        const w = st.washer;
        const wCard = document.getElementById('washer_card');
        const wPill = document.getElementById('washer_status_pill');
        const wJob = document.getElementById('washer_job_state');
        const wTemp = document.getElementById('washer_water_temp');
        const wSpin = document.getElementById('washer_spin_speed');
        const wRem = document.getElementById('washer_remaining_time');

        if (wPill) {
            wPill.innerText = w.job_state_label || 'In Standby';
            wPill.className = 'appliance-status-pill ' + (w.is_running ? 'pill-active' : (w.is_on ? 'pill-on' : 'pill-standby'));
        }
        if (wCard) {
            wCard.className = 'appliance-card ' + (w.is_running ? 'is-running' : (w.is_on ? 'is-on' : 'is-standby'));
        }
        if (wJob) wJob.innerText = w.job_state_label || 'Pronto';
        if (wTemp) wTemp.innerText = w.water_temp || 'Auto';
        if (wSpin) wSpin.innerText = w.spin_speed || 'Auto';
        if (wRem) wRem.innerText = w.remaining_min ? formatDurationItalian(w.remaining_min) : '--';
    }

    // Lavastoviglie
    if (st.dishwasher) {
        const dw = st.dishwasher;
        const dwCard = document.getElementById('dishwasher_card');
        const dwPill = document.getElementById('dishwasher_status_pill');
        const dwJob = document.getElementById('dishwasher_job_state');
        const dwCycle = document.getElementById('dishwasher_cycle_name');
        const dwRem = document.getElementById('dishwasher_remaining_time');
        const dwEst = document.getElementById('dishwasher_finish_est');

        if (dwPill) {
            dwPill.innerText = dw.job_state_label || 'In Standby';
            dwPill.className = 'appliance-status-pill ' + (dw.is_running ? 'pill-active' : (dw.is_on ? 'pill-on' : 'pill-standby'));
        }
        if (dwCard) {
            dwCard.className = 'appliance-card ' + (dw.is_running ? 'is-running' : (dw.is_on ? 'is-on' : 'is-standby'));
        }
        if (dwJob) dwJob.innerText = dw.job_state_label || 'Pronto';
        if (dwCycle) dwCycle.innerText = dw.cycle_name || 'Auto / Eco';
        if (dwRem) dwRem.innerText = dw.remaining_min ? formatDurationItalian(dw.remaining_min) : '--';
        if (dwEst) dwEst.innerText = dw.finish_estimate || '--:--';
    }
}

function syncSmartThingsDevices() {
    const btn = document.getElementById('st_sync_btn');
    if (btn) {
        btn.innerHTML = `<span class="pulse-dot"></span> <span>⏳ Sincronizzazione...</span>`;
    }
    fetch('/api/smartthings/sync', { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (res) updateSmartThingsUI(res);
        })
        .finally(() => {
            const btn2 = document.getElementById('st_sync_btn');
            if (btn2) {
                btn2.innerHTML = `<span class="pulse-dot"></span> <span id="st_status_text">🟢 SmartThings Connesso</span>`;
            }
        });
}

let healthStepsChartInstance = null;

function renderHealthStepsMiniChart(chartData) {
    const canvas = document.getElementById('healthStepsMiniChart');
    if (!canvas || typeof Chart === 'undefined') return;
    if (!chartData || !chartData.labels || !chartData.labels.length) return;

    const ctx = canvas.getContext('2d');
    if (healthStepsChartInstance) {
        healthStepsChartInstance.data.labels = chartData.labels;
        healthStepsChartInstance.data.datasets[0].data = chartData.steps;
        healthStepsChartInstance.data.datasets[0].backgroundColor = chartData.steps.map(s => s >= 8000 ? 'rgba(16, 185, 129, 0.85)' : 'rgba(56, 189, 248, 0.8)');
        healthStepsChartInstance.update('none');
        return;
    }

    healthStepsChartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: chartData.labels,
            datasets: [{
                label: 'Passi Giornalieri',
                data: chartData.steps,
                backgroundColor: chartData.steps.map(s => s >= 8000 ? 'rgba(16, 185, 129, 0.85)' : 'rgba(56, 189, 248, 0.8)'),
                borderRadius: 4,
                borderSkipped: false,
                maxBarThickness: 18
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: 'rgba(15, 23, 42, 0.95)',
                    titleColor: '#f8fafc',
                    bodyColor: '#38bdf8',
                    borderColor: 'rgba(255,255,255,0.1)',
                    borderWidth: 1,
                    callbacks: {
                        label: function(ctx) {
                            const steps = ctx.raw || 0;
                            const cal = chartData.calories ? chartData.calories[ctx.dataIndex] : 0;
                            const res = [`👟 ${Number(steps).toLocaleString('it-IT')} passi`];
                            if (cal) res.push(`🔥 ${cal} kcal`);
                            return res;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: '#64748b', font: { size: 10 } }
                },
                y: {
                    beginAtZero: true,
                    grid: { color: 'rgba(255, 255, 255, 0.05)' },
                    ticks: {
                        color: '#64748b',
                        font: { size: 10 },
                        callback: function(val) {
                            return (val >= 1000) ? (val / 1000) + 'k' : val;
                        }
                    }
                }
            }
        }
    });
}

let healthWeightChartInstance = null;

function renderHealthWeightMiniChart(weightData) {
    const canvas = document.getElementById('healthWeightMiniChart');
    if (!canvas || typeof Chart === 'undefined') return;
    if (!weightData || !weightData.labels || !weightData.labels.length) return;

    const ctx = canvas.getContext('2d');
    if (healthWeightChartInstance) {
        healthWeightChartInstance.data.labels = weightData.labels;
        healthWeightChartInstance.data.datasets[0].data = weightData.weights;
        if (healthWeightChartInstance.data.datasets[1] && weightData.fats) {
            healthWeightChartInstance.data.datasets[1].data = weightData.fats;
        }
        if (healthWeightChartInstance.data.datasets[2] && weightData.leans) {
            healthWeightChartInstance.data.datasets[2].data = weightData.leans;
        }
        healthWeightChartInstance.update('none');
        return;
    }

    healthWeightChartInstance = new Chart(ctx, {
        type: 'line',
        data: {
            labels: weightData.labels,
            datasets: [
                {
                    label: 'Peso (kg)',
                    data: weightData.weights,
                    borderColor: '#fbbf24',
                    backgroundColor: 'rgba(245, 158, 11, 0.1)',
                    borderWidth: 2.5,
                    pointRadius: 4,
                    pointHoverRadius: 7,
                    pointBackgroundColor: '#fbbf24',
                    tension: 0.3,
                    fill: false,
                    yAxisID: 'y'
                },
                {
                    label: 'Massa Grassa (%)',
                    data: weightData.fats || [],
                    borderColor: '#ef4444',
                    borderDash: [4, 4],
                    borderWidth: 1.8,
                    pointRadius: 3,
                    pointHoverRadius: 6,
                    pointBackgroundColor: '#ef4444',
                    tension: 0.3,
                    fill: false,
                    yAxisID: 'y1'
                },
                {
                    label: 'Massa Magra (kg)',
                    data: weightData.leans || [],
                    borderColor: '#38bdf8',
                    borderWidth: 1.5,
                    pointRadius: 0,
                    tension: 0.3,
                    fill: false,
                    yAxisID: 'y'
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                mode: 'index',
                intersect: false
            },
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: 'rgba(15, 23, 42, 0.95)',
                    titleColor: '#f8fafc',
                    borderColor: 'rgba(255,255,255,0.1)',
                    borderWidth: 1,
                    callbacks: {
                        label: function(ctx) {
                            if (ctx.datasetIndex === 0) return `⚖️ Peso: ${ctx.raw} kg`;
                            if (ctx.datasetIndex === 1) return `🥩 Grasso: ${ctx.raw}%`;
                            if (ctx.datasetIndex === 2) return `💪 Magra: ${ctx.raw} kg`;
                            return `${ctx.dataset.label}: ${ctx.raw}`;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: '#64748b', font: { size: 10 } }
                },
                y: {
                    type: 'linear',
                    display: true,
                    position: 'left',
                    grid: { color: 'rgba(255, 255, 255, 0.05)' },
                    ticks: {
                        color: '#fbbf24',
                        font: { size: 10 },
                        callback: function(val) { return val + ' kg'; }
                    }
                },
                y1: {
                    type: 'linear',
                    display: true,
                    position: 'right',
                    grid: { drawOnChartArea: false },
                    ticks: {
                        color: '#ef4444',
                        font: { size: 10 },
                        callback: function(val) { return val + '%'; }
                    }
                }
            }
        }
    });
}

function updateHealthUI(health) {
    if (!health) return;
    const sec = document.getElementById('health_dashboard_section');
    if (!sec) return;

    if (!health.is_available) {
        // Non nascondere se la dashboard è già caricata con baseline
    } else {
        sec.style.display = 'block';
    }

    if (health.device_name) {
        const dName = document.getElementById('health_device_name');
        if (dName) dName.innerText = health.device_name;
    }

    if (health.battery_pct !== undefined && health.battery_pct !== null) {
        const battBadge = document.getElementById('health_battery_badge');
        const battVal = document.getElementById('health_battery_val');
        if (battBadge) battBadge.style.display = 'inline-flex';
        if (battVal) battVal.innerText = `${health.battery_pct}%`;
    }

    if (health.watch_battery_pct !== undefined && health.watch_battery_pct !== null) {
        const watchBadge = document.getElementById('health_watch_battery_badge');
        const watchVal = document.getElementById('health_watch_battery_val');
        if (watchBadge) watchBadge.style.display = 'inline-flex';
        if (watchVal) watchVal.innerText = `${health.watch_battery_pct}%`;
    }

    // 1. Passi
    if (health.steps) {
        const s = health.steps;
        const stepsEl = document.getElementById('health_daily_steps');
        const stepsPct = document.getElementById('health_steps_pct_badge');
        const stepsBar = document.getElementById('health_steps_bar');
        const distEl = document.getElementById('health_distance_val');
        const floorsEl = document.getElementById('health_floors_val');
        const odoEl = document.getElementById('health_odometer_val');
        const tabBadge = document.getElementById('tab_badge_health');

        if (stepsEl && s.daily !== undefined) stepsEl.innerText = Number(s.daily).toLocaleString('it-IT');
        if (stepsPct && s.pct !== undefined) stepsPct.innerText = `${s.pct}%`;
        if (stepsBar && s.pct !== undefined) stepsBar.style.width = `${s.pct}%`;
        if (distEl && s.distance_km !== undefined) distEl.innerText = `${s.distance_km} km`;
        if (floorsEl && s.floors !== undefined) floorsEl.innerText = s.floors;
        if (odoEl && s.total_odometer !== undefined) odoEl.innerText = Number(s.total_odometer).toLocaleString('it-IT');
        if (tabBadge && s.daily !== undefined) tabBadge.innerText = `${Number(s.daily).toLocaleString('it-IT')} 👟`;

        const srcLabel = document.getElementById('health_steps_source_label');
        if (srcLabel && s.source) srcLabel.innerText = s.source;

        const timeLabel = document.getElementById('health_steps_updated_time');
        if (timeLabel) {
            if (s.last_updated_formatted) {
                timeLabel.innerText = s.last_updated_formatted;
                timeLabel.style.display = 'inline';
            } else {
                timeLabel.style.display = 'none';
            }
        }
    }

    // 2. Calorie
    if (health.calories) {
        const c = health.calories;
        const totCal = document.getElementById('health_total_cal');
        const actPct = document.getElementById('health_active_pct_badge');
        const calBar = document.getElementById('health_cal_bar');
        const actCal = document.getElementById('health_active_cal');
        const basalCal = document.getElementById('health_basal_cal');

        if (totCal && c.total_kcal !== undefined && c.total_kcal !== null) totCal.innerText = Math.round(c.total_kcal);
        if (actPct && c.active_pct !== undefined) actPct.innerText = `${c.active_pct}% attive`;
        if (calBar && c.active_pct !== undefined) calBar.style.width = `${c.active_pct}%`;
        if (actCal && c.active_kcal !== undefined && c.active_kcal !== null) actCal.innerText = `${c.active_kcal} kcal`;
        if (basalCal && c.basal_kcal !== undefined && c.basal_kcal !== null) basalCal.innerText = `${Math.round(c.basal_kcal)} kcal`;
    }

    // 3. Cardio, SpO2 & Sonno
    if (health.heart) {
        const h = health.heart;
        const hrEl = document.getElementById('health_heart_rate');
        const hrPill = document.getElementById('health_heart_status_pill');
        const spo2El = document.getElementById('health_spo2_val');
        const vo2El = document.getElementById('health_vo2_val');

        if (hrEl && h.rate_bpm !== undefined && h.rate_bpm !== null) hrEl.innerText = h.rate_bpm;
        if (hrPill && h.status) {
            hrPill.innerText = h.status;
            hrPill.className = `appliance-status-pill ${h.badge_class || 'pill-standby'}`;
        }
        if (spo2El && h.spo2_pct !== undefined && h.spo2_pct !== null) spo2El.innerText = `${h.spo2_pct}%`;
        if (vo2El && h.vo2_max !== undefined && h.vo2_max !== null) vo2El.innerText = h.vo2_max;
    }

    if (health.sleep) {
        const sl = health.sleep;
        const sleepEl = document.getElementById('health_sleep_formatted');
        if (sleepEl && sl.duration_formatted) sleepEl.innerText = sl.duration_formatted;
    }

    // 4. Composizione Corporea
    if (health.body) {
        const b = health.body;
        const wBadge = document.getElementById('health_weight_badge');
        const fatEl = document.getElementById('health_body_fat_val');
        const leanEl = document.getElementById('health_lean_mass_val');
        const waterEl = document.getElementById('health_water_val');
        const boneEl = document.getElementById('health_bone_val');
        const subSrc = document.getElementById('health_body_source_sub');
        const dateSub = document.getElementById('health_body_date_sub');

        if (wBadge && b.weight_kg !== undefined && b.weight_kg !== null) wBadge.innerText = `${b.weight_kg} kg`;
        if (fatEl && b.fat_pct !== undefined && b.fat_pct !== null) fatEl.innerText = b.fat_pct;
        if (leanEl && b.lean_mass_kg !== undefined && b.lean_mass_kg !== null) leanEl.innerText = `${b.lean_mass_kg} kg`;
        if (waterEl && b.water_mass_kg !== undefined && b.water_mass_kg !== null) waterEl.innerText = `${b.water_mass_kg} kg`;
        if (boneEl && b.bone_mass_kg !== undefined && b.bone_mass_kg !== null) boneEl.innerText = `${b.bone_mass_kg} kg`;
        if (subSrc && b.source_label) subSrc.innerText = `Analisi BIA • ${b.source_label}`;
        if (dateSub && b.measured_at_formatted) {
            dateSub.innerHTML = `🕒 Ultima pesata: <strong>${b.measured_at_formatted}</strong>`;
            dateSub.style.display = 'block';
        }
    }

    // 5. Medie Storiche & KPI Analitici
    if (health.analytics) {
        const a = health.analytics;
        const avg7d = document.getElementById('health_kpi_avg_7d');
        const avgCal7d = document.getElementById('health_kpi_avg_cal_7d');
        const avgM = document.getElementById('health_kpi_avg_month');
        const totM = document.getElementById('health_kpi_tot_month');
        const maxSteps = document.getElementById('health_kpi_max_steps');
        const maxDate = document.getElementById('health_kpi_max_date');
        const avgSleep = document.getElementById('health_kpi_avg_sleep');

        if (avg7d && a.avg_daily_steps_7d !== undefined) avg7d.innerText = Number(a.avg_daily_steps_7d).toLocaleString('it-IT');
        if (avgCal7d && a.avg_daily_cal_7d !== undefined) avgCal7d.innerText = `~${a.avg_daily_cal_7d} kcal/die`;
        if (avgM && a.current_month_avg_daily_steps !== undefined) avgM.innerText = Number(a.current_month_avg_daily_steps).toLocaleString('it-IT');
        if (totM && a.current_month_total_steps !== undefined) totM.innerText = Number(a.current_month_total_steps).toLocaleString('it-IT');
        if (maxSteps && a.max_steps_record && a.max_steps_record.steps !== undefined) maxSteps.innerText = Number(a.max_steps_record.steps).toLocaleString('it-IT');
        if (maxDate && a.max_steps_record && a.max_steps_record.date) maxDate.innerText = `il ${a.max_steps_record.date}`;
        if (avgSleep && a.avg_sleep_7d !== undefined) avgSleep.innerText = a.avg_sleep_7d;

        if (a.chart_data_14d) {
            renderHealthStepsMiniChart(a.chart_data_14d);
        }
        if (a.weight_chart_30d) {
            renderHealthWeightMiniChart(a.weight_chart_30d);
        }
    }
}

function updateHealthLive() {
    if (document.hidden) return;
    fetch('/api/health/summary')
        .then(r => r.json())
        .then(res => {
            if (res && res.is_available) {
                updateHealthUI(res);
            }
        })
        .catch(err => console.debug('Health live poll error:', err));
}

function syncHealthLiveMetrics(e) {
    if (e && e.preventDefault) e.preventDefault();

    const headerBtn = document.getElementById('health_sync_btn');
    const headerText = document.getElementById('health_status_text');
    const stepsBtn = document.getElementById('btn_sync_steps');
    const stepsBtnText = document.getElementById('btn_sync_steps_text');

    if (headerBtn) {
        headerBtn.classList.add('is-syncing');
        if (headerText) headerText.innerText = '⏳ Sincronizzazione...';
    }
    if (stepsBtn) {
        stepsBtn.classList.add('is-syncing');
        if (stepsBtnText) stepsBtnText.innerText = 'Aggiornamento...';
    }

    fetch('/api/health/sync', { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (res) {
                updateHealthUI(res);
                const syncTime = res.synced_at || new Date().toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
                if (headerText) headerText.innerText = `🟢 Sincronizzato alle ${syncTime}`;
                if (stepsBtnText) stepsBtnText.innerText = `Aggiornato alle ${syncTime}`;

                if (typeof showToast === 'function') {
                    const stepCount = (res.steps && res.steps.daily !== undefined) ? Number(res.steps.daily).toLocaleString('it-IT') : '0';
                    showToast(`Passi aggiornati: ${stepCount} passi`);
                }
            }
        })
        .catch(err => {
            console.error('Errore sincronizzazione salute:', err);
            if (headerText) headerText.innerText = '⚠️ Errore sync';
            if (stepsBtnText) stepsBtnText.innerText = 'Riprova';
        })
        .finally(() => {
            setTimeout(() => {
                if (headerBtn) {
                    headerBtn.classList.remove('is-syncing');
                }
                if (stepsBtn) {
                    stepsBtn.classList.remove('is-syncing');
                    if (stepsBtnText && stepsBtnText.innerText !== 'Riprova') {
                        stepsBtnText.innerText = 'Sincronizza';
                    }
                }
            }, 2500);
        });
}

function loadHealthHistoryOnStartup() {
    const canvas = document.getElementById('healthStepsMiniChart');
    const weightCanvas = document.getElementById('healthWeightMiniChart');
    if (!canvas && !weightCanvas) return;
    fetch('/api/health/history?days=30')
        .then(r => r.json())
        .then(data => {
            if (data && data.analytics) {
                if (data.analytics.chart_data_14d) {
                    renderHealthStepsMiniChart(data.analytics.chart_data_14d);
                }
                if (data.analytics.weight_chart_30d) {
                    renderHealthWeightMiniChart(data.analytics.weight_chart_30d);
                }
            }
        })
        .catch(err => console.warn('Errore caricamento storico salute:', err));
}

function updateTuyaUI(tuya) {
    if (!tuya) return;

    // Totale potenza assorbita
    const totalWEl = document.getElementById('tuya_total_w_val');
    if (totalWEl && tuya.total_plug_power_w !== undefined) {
        totalWEl.innerText = `${tuya.total_plug_power_w} W`;
    }

    // Badge status
    const statusText = document.getElementById('tuya_status_text');
    if (statusText && tuya.enabled_devices_count !== undefined) {
        statusText.innerText = `🟢 ${tuya.enabled_devices_count} Attivi`;
    }

    // Aggiornamento singole card
    const devs = tuya.enabled_devices || [];
    devs.forEach(dev => {
        const id = dev.id;
        
        // Power W
        const pEl = document.getElementById(`tuya_p_${id}`);
        if (pEl && dev.power_w !== undefined) {
            pEl.innerText = `${dev.power_w} W`;
            pEl.style.color = (dev.power_w > 50) ? '#38bdf8' : 'var(--text)';
        }

        // Voltage V
        const vEl = document.getElementById(`tuya_v_${id}`);
        if (vEl && dev.voltage_v !== undefined) {
            vEl.innerText = `${dev.voltage_v} V`;
        }

        // Current A
        const iEl = document.getElementById(`tuya_i_${id}`);
        if (iEl && dev.current_a !== undefined) {
            iEl.innerText = `${dev.current_a} A`;
        }

        // State Text
        const stateEl = document.getElementById(`tuya_state_${id}`);
        if (stateEl && dev.is_on !== null && dev.is_on !== undefined) {
            stateEl.innerText = dev.is_on ? 'Alimentato' : 'Spento';
        }

        // Pill button
        const pill = document.getElementById(`tuya_pill_${id}`);
        if (pill && dev.is_on !== null && dev.is_on !== undefined) {
            pill.className = `appliance-status-pill ${dev.is_on ? 'pill-active' : 'pill-standby'}`;
            pill.innerText = dev.is_on ? '🟢 ON' : '⚪ OFF';
        }

        // Card container class
        const card = document.getElementById(`tuya_card_${id}`);
        if (card && dev.is_on !== null && dev.is_on !== undefined) {
            if (dev.is_on) {
                card.classList.add('is-on');
                card.classList.remove('is-standby');
            } else {
                card.classList.remove('is-on');
                card.classList.add('is-standby');
            }
        }
    });
}

async function toggleTuyaFromDashboard(deviceId) {
    const pill = document.getElementById(`tuya_pill_${deviceId}`);
    if (pill) {
        pill.innerText = '⏳ ...';
    }
    try {
        const resp = await fetch(`/api/tuya/device/${deviceId}/toggle`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({})
        });
        const res = await resp.json();
        // Refresh immediato
        setTimeout(async () => {
            const sumResp = await fetch('/api/tuya/summary');
            const summary = await sumResp.json();
            updateTuyaUI(summary);
        }, 1200);
    } catch (e) {
        console.error('Errore toggle Tuya:', e);
    }
}

async function sendTuyaCommand(deviceId, commands) {
    try {
        const resp = await fetch(`/api/tuya/device/${deviceId}/command`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ commands: commands })
        });
        const res = await resp.json();
        setTimeout(async () => {
            const sumResp = await fetch('/api/tuya/summary');
            const summary = await sumResp.json();
            updateTuyaUI(summary);
        }, 1200);
        return res;
    } catch (e) {
        console.error('Errore invio comando Tuya:', e);
    }
}

async function controlTuyaCurtain(deviceId, action) {
    try {
        const resp = await fetch(`/api/tuya/device/${deviceId}/curtain`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: action })
        });
        const res = await resp.json();
        setTimeout(async () => {
            const sumResp = await fetch('/api/tuya/summary');
            const summary = await sumResp.json();
            updateTuyaUI(summary);
        }, 1200);
        return res;
    } catch (e) {
        console.error('Errore comando persiana:', e);
    }
}

function syncTuyaLiveDevices() {
    const btn = document.getElementById('tuya_sync_btn');
    if (btn) {
        btn.innerHTML = `<span class="pulse-dot"></span> <span>⏳ Sincronizzazione...</span>`;
    }
    fetch('/api/tuya/sync', { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (res) updateTuyaUI(res);
        })
        .finally(() => {
            const btn2 = document.getElementById('tuya_sync_btn');
            if (btn2) {
                btn2.innerHTML = `<span class="pulse-dot"></span> <span id="tuya_status_text">🟢 Sincronizzato</span>`;
            }
        });
}

/* ==========================================================================
   DASHBOARD TAB NAVIGATION & HASH ROUTING
   ========================================================================== */
function switchDashboardTab(tabId) {
    if (!tabId) return;

    // Seleziona tutti i bottoni e i panelli
    const tabButtons = document.querySelectorAll('.dash-tab-btn');
    const tabPanes = document.querySelectorAll('.dashboard-tab-pane');

    if (!tabButtons.length || !tabPanes.length) return;

    // Disattiva tutti i tab
    tabButtons.forEach(btn => btn.classList.remove('active'));
    tabPanes.forEach(pane => pane.classList.remove('active'));

    // Normalizza ID
    const cleanId = tabId.replace(/^#/, '').toLowerCase();
    const btnId = 'tab_btn_' + cleanId.replace(/-/g, '_');
    const paneId = 'pane_' + cleanId.replace(/-/g, '_');

    // Attiva bottone e pannello corrispondente
    const targetBtn = document.getElementById(btnId);
    const targetPane = document.getElementById(paneId);

    if (targetBtn && targetPane) {
        targetBtn.classList.add('active');
        targetPane.classList.add('active');

        // Salva preferenza in localStorage
        try {
            localStorage.setItem('ecowitt_dashboard_active_tab', cleanId);
        } catch (e) {
            console.warn('LocalStorage error:', e);
        }

        // Aggiorna URL Hash senza causare jump
        if (history.replaceState) {
            history.replaceState(null, null, '#' + cleanId);
        }

        // Se passiamo al tab meteo, ridimensiona grafici Chart.js se presenti
        if (cleanId === 'weather' && window.quickChartInstance) {
            try {
                window.quickChartInstance.resize();
            } catch (e) {}
        } else if (cleanId === 'energy_home' || cleanId === 'energy-home') {
            if (typeof fetchAndRenderDashboardBreakdown === 'function') {
                fetchAndRenderDashboardBreakdown(false);
            }
        } else if (cleanId === 'health') {
            if (typeof loadHealthHistoryOnStartup === 'function') {
                loadHealthHistoryOnStartup();
            }
            if (window.healthStepsChartInstance) {
                try {
                    window.healthStepsChartInstance.resize();
                } catch (e) {}
            }
            if (window.healthWeightChartInstance) {
                try {
                    window.healthWeightChartInstance.resize();
                } catch (e) {}
            }
        }
    }
}

function initDashboardTabs() {
    const tabsNav = document.getElementById('dashboard_tabs');
    if (!tabsNav) return;

    // 1. Controlla se c'è un hash nell'URL
    const hash = window.location.hash ? window.location.hash.replace(/^#/, '') : null;

    // La Home apre sempre il meteo; la vista Energia si raggiunge con /#energy-home (menu "Altro")
    const validTabs = ['weather', 'energy-home'];
    const initialTab = (hash && validTabs.includes(hash)) ? hash : 'weather';

    switchDashboardTab(initialTab);

    window.addEventListener('hashchange', () => {
        const h = window.location.hash.replace(/^#/, '');
        if (validTabs.includes(h)) {
            switchDashboardTab(h);
            window.scrollTo({ top: 0 });
        }
    });

    // Il mini grafico 24h sta nei dettagli (chiusi): va ridimensionato quando vengono aperti
    const details = document.getElementById('home_details');
    if (details) {
        details.addEventListener('toggle', () => {
            if (details.open && window.quickChartInstance) {
                try { window.quickChartInstance.resize(); } catch (e) {}
            }
        });
    }

    // Ascolta cambi hash manuali (es. back button del browser)
    window.addEventListener('hashchange', () => {
        const currentHash = window.location.hash ? window.location.hash.replace(/^#/, '') : 'weather';
        if (validTabs.includes(currentHash)) {
            switchDashboardTab(currentHash);
        }
    });
}

// ----------------- GESTIONE DATABASE & SENSOR ALIASES -----------------

async function triggerDbMaintenance() {
    const resEl = document.getElementById('db_maintenance_result');
    if (resEl) {
        resEl.style.display = 'block';
        resEl.style.color = '#38bdf8';
        resEl.innerText = '⏳ Compattazione e ottimizzazione in corso...';
    }
    try {
        const resp = await fetch('/api/system/maintenance?retention_days=60', { method: 'POST' });
        const data = await resp.json();
        if (data.status === 'success') {
            if (resEl) {
                resEl.style.color = '#10b981';
                resEl.innerText = `✅ Manutenzione completata con successo! Ore compattate: ${data.compressed_hours}, record purificati: ${data.weather_records_purged}.`;
            }
            if (data.stats_after) {
                const s = data.stats_after;
                const sizeEl = document.getElementById('db_size_val');
                const wCntEl = document.getElementById('db_weather_cnt');
                const eCntEl = document.getElementById('db_energy_cnt');
                if (sizeEl) sizeEl.innerText = s.db_size_mb + ' MB';
                if (wCntEl) wCntEl.innerText = s.weather_records_count;
                if (eCntEl) eCntEl.innerText = s.energy_records_count;
            }
        } else {
            if (resEl) {
                resEl.style.color = '#ef4444';
                resEl.innerText = '❌ Errore durante la manutenzione.';
            }
        }
    } catch (e) {
        if (resEl) {
            resEl.style.color = '#ef4444';
            resEl.innerText = '❌ Errore di connessione: ' + e.message;
        }
    }
}

async function saveSensorAlias(sensorId, aliasVal) {
    const statusEl = document.getElementById('sensor_alias_status');
    if (statusEl) {
        statusEl.style.display = 'block';
        statusEl.style.color = '#38bdf8';
        statusEl.innerText = 'Salvataggio...';
    }
    try {
        const resp = await fetch('/api/sensors/aliases', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ sensor_id: sensorId, alias: aliasVal })
        });
        const d = await resp.json();
        if (d.status === 'saved') {
            if (statusEl) {
                statusEl.style.color = '#10b981';
                statusEl.innerText = `✅ Alias per ${sensorId} salvato con successo: "${aliasVal || '(predefinito)'}"`;
                setTimeout(() => { statusEl.style.display = 'none'; }, 4000);
            }
        }
    } catch (e) {
        if (statusEl) {
            statusEl.style.color = '#ef4444';
            statusEl.innerText = '❌ Errore durante il salvataggio: ' + e.message;
        }
    }
}

// =========================================================================
// MODALE DETTAGLIO CONSUMI CASA (CHI STA CONSUMANDO ADESSO)
// =========================================================================

let houseBreakdownTimer = null;

function openHouseConsumptionModal() {
    const backdrop = document.getElementById('house-consumption-modal-backdrop');
    if (!backdrop) return;
    backdrop.classList.add('show');
    document.body.style.overflow = 'hidden';

    fetchAndRenderHouseBreakdown(true);

    if (houseBreakdownTimer) clearInterval(houseBreakdownTimer);
    houseBreakdownTimer = setInterval(() => {
        fetchAndRenderHouseBreakdown(false);
    }, 4000);
}

function closeHouseConsumptionModal(e) {
    if (e && e.target !== document.getElementById('house-consumption-modal-backdrop') &&
        !e.target.classList.contains('modal-close-btn') &&
        !e.target.closest('.modal-close-btn') &&
        !e.target.classList.contains('btn-secondary')) {
        return;
    }

    const backdrop = document.getElementById('house-consumption-modal-backdrop');
    if (backdrop) {
        backdrop.classList.remove('show');
    }
    document.body.style.overflow = '';

    if (houseBreakdownTimer) {
        clearInterval(houseBreakdownTimer);
        houseBreakdownTimer = null;
    }
}

// Chiusura con tasto Escape
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        const backdrop = document.getElementById('house-consumption-modal-backdrop');
        if (backdrop && backdrop.classList.contains('show')) {
            closeHouseConsumptionModal();
        }
    }
});

let houseBreakdownInFlight = false;

async function fetchAndRenderHouseBreakdown(forceSpinner = false) {
    const bodyEl = document.getElementById('house-modal-body');
    const refreshBtn = document.getElementById('house-modal-refresh-btn');
    if (!bodyEl) return;
    // Niente richieste accavallate se il backend è lento, niente polling a schermo spento
    if (houseBreakdownInFlight || (!forceSpinner && document.hidden)) return;
    houseBreakdownInFlight = true;
    try {
        await _fetchAndRenderHouseBreakdown(bodyEl, refreshBtn, forceSpinner);
    } finally {
        houseBreakdownInFlight = false;
    }
}

async function _fetchAndRenderHouseBreakdown(bodyEl, refreshBtn, forceSpinner) {

    if (forceSpinner && !bodyEl.querySelector('.consumption-overview-card')) {
        bodyEl.innerHTML = `
            <div class="modal-loading-placeholder">
                <div class="spinner"></div>
                <p>Analisi consumi e dispositivi in corso...</p>
            </div>
        `;
    }

    if (refreshBtn) refreshBtn.classList.add('loading');

    try {
        const resp = await fetch('/api/energy/house-breakdown');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        renderHouseBreakdown(data);
    } catch (err) {
        console.error('Errore recupero dettaglio consumi:', err);
        if (forceSpinner) {
            bodyEl.innerHTML = `
                <div class="modal-quick-state-card state-card-off" style="text-align:center; padding: 2rem;">
                    <div style="font-size:2.5rem; margin-bottom:0.5rem;">⚠️</div>
                    <h4>Impossibile caricare il dettaglio consumi</h4>
                    <p style="font-size:0.85rem; color:var(--text-dim); margin-top:0.25rem;">${err.message || 'Verifica la connessione con Aton Storage e i servizi smart.'}</p>
                    <button type="button" class="btn btn-primary" style="margin-top:1rem;" onclick="fetchAndRenderHouseBreakdown(true)">Riprova</button>
                </div>
            `;
        }
    } finally {
        if (refreshBtn) refreshBtn.classList.remove('loading');
    }
}

function renderHouseBreakdown(d) {
    const bodyEl = document.getElementById('house-modal-body');
    const metaEl = document.getElementById('house-modal-meta');
    const tickerEl = document.getElementById('house-modal-ticker-text');
    if (!bodyEl) return;

    const totalW = Math.round(d.total_house_w || 0);
    const monW = Math.round(d.monitored_power_w || 0);
    const unmonW = Math.round(d.unmonitored_power_w || 0);
    const monPct = d.monitored_pct || 0;
    const unmonPct = d.unmonitored_pct || 0;
    const todayKwh = d.total_house_kwh || '0.0';

    if (metaEl) {
        metaEl.innerText = `Carico totale: ${totalW} W • Consumo oggi: ${todayKwh} kWh`;
    }
    if (tickerEl) {
        const now = new Date().toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        tickerEl.innerText = `Live (${now}) • Aton, SmartThings & Tuya`;
    }

    const activeList = d.active_consumers || [];
    const standbyList = d.standby_devices || [];

    let activeCardsHtml = '';
    if (activeList.length === 0) {
        activeCardsHtml = `
            <div class="empty-consumers-box">
                <span class="empty-icon">🔌</span>
                <p>Nessun dispositivo smart con assorbimento attivo rilevato al momento.</p>
                <small>Il carico domestico attuale (${totalW} W) è assorbito da carichi tradizionali o in standby.</small>
            </div>
        `;
    } else {
        activeCardsHtml = activeList.map(c => {
            const pW = c.power_w !== undefined ? Math.round(c.power_w * 10) / 10 : 0;
            const pct = c.percent_of_total || 0;
            const isPlug = c.type === 'plug' || c.ecosystem === 'tuya';
            const isAppliance = c.type === 'appliance' || c.ecosystem === 'smartthings';
            const isClimate = c.type === 'climate' || c.ecosystem === 'thinq';

            let powerBadge = '';
            if (pW > 0) {
                powerBadge = `<span class="consumer-power-tag high-power">⚡ <strong>${pW}</strong> W</span>`;
            } else if (c.is_unmetered_active || (isClimate && c.is_on)) {
                powerBadge = `<span class="consumer-power-tag running-climate" style="background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.3);">❄️ In Funzione (Totale Casa)</span>`;
            } else if (c.is_running) {
                powerBadge = `<span class="consumer-power-tag running-app">🫧 In Funzione</span>`;
            } else if (c.is_on) {
                powerBadge = `<span class="consumer-power-tag active-state">🟢 Acceso</span>`;
            }

            let telemetryLine = '';
            if (c.voltage_v || c.current_a) {
                telemetryLine = `<span class="consumer-va-chip">⚡ ${c.voltage_v || 230} V • ${c.current_a || 0} A</span>`;
            }

            let toggleBtn = '';
            if (c.can_toggle) {
                toggleBtn = `
                    <button type="button" class="consumer-toggle-btn ${c.is_on ? 'btn-turn-off' : 'btn-turn-on'}"
                            onclick="toggleDeviceFromHouseModal('${c.ecosystem}', '${c.raw_id}', ${c.is_on})"
                            title="${c.is_on ? 'Spegni dispositivo' : 'Accendi dispositivo'}">
                        ${c.is_on ? 'Spegni' : 'Accendi'}
                    </button>
                `;
            }

            return `
                <div class="consumer-card ${pW > 100 ? 'consumer-card-high' : ''}">
                    <div class="consumer-card-main">
                        <div class="consumer-icon-wrap">
                            <span class="consumer-icon">${c.icon || '🔌'}</span>
                        </div>
                        <div class="consumer-info">
                            <div class="consumer-title-row">
                                <span class="consumer-name">${escapeHtml(c.name)}</span>
                                ${powerBadge}
                            </div>
                            <div class="consumer-sub-row">
                                <span class="consumer-category">${escapeHtml(c.category_label || 'Dispositivo Smart')}</span>
                                <span class="consumer-status-desc">${c.status_text || ''}</span>
                            </div>
                            ${telemetryLine ? `<div class="consumer-telemetry-row">${telemetryLine}</div>` : ''}
                        </div>
                    </div>

                    ${pct > 0 ? `
                        <div class="consumer-meter-wrap">
                            <div class="consumer-meter-bar">
                                <div class="consumer-meter-fill" style="width: ${Math.min(100, Math.max(3, pct))}%;"></div>
                            </div>
                            <span class="consumer-meter-label">${pct}% del carico casa</span>
                        </div>
                    ` : ''}

                    ${toggleBtn ? `<div class="consumer-action-row">${toggleBtn}</div>` : ''}
                </div>
            `;
        }).join('');
    }

    // Standby devices list
    let standbyHtml = '';
    if (standbyList.length > 0) {
        const standbyItems = standbyList.map(s => `
            <div class="standby-mini-item">
                <span class="standby-icon">${s.icon || '🔌'}</span>
                <div class="standby-details">
                    <span class="standby-name">${escapeHtml(s.name)}</span>
                    <span class="standby-meta">${escapeHtml(s.category_label || 'Smart')} • 0 W (Standby/Spento)</span>
                </div>
                ${s.can_toggle ? `
                    <button type="button" class="btn-mini-on" onclick="toggleDeviceFromHouseModal('${s.ecosystem}', '${s.raw_id}', false)" title="Accendi">
                        Accendi
                    </button>
                ` : ''}
            </div>
        `).join('');

        standbyHtml = `
            <details class="standby-accordion">
                <summary class="standby-summary">
                    <span>💤 Altri dispositivi monitorati in Standby o Spenti (${standbyList.length})</span>
                    <span class="accordion-chevron">▾</span>
                </summary>
                <div class="standby-list-grid">
                    ${standbyItems}
                </div>
            </details>
        `;
    }

    // Il re-render periodico non deve richiudere l'accordion né far saltare lo scroll
    const standbyWasOpen = !!bodyEl.querySelector('.standby-accordion[open]');
    const scrollEl = bodyEl.closest('.modal-content, .modal-dialog') || bodyEl;
    const prevScroll = scrollEl.scrollTop;
    requestAnimationFrame(() => {
        if (standbyWasOpen) bodyEl.querySelector('.standby-accordion')?.setAttribute('open', '');
        scrollEl.scrollTop = prevScroll;
    });

    bodyEl.innerHTML = `
        <!-- PANORAMICA RIPARTIZIONE -->
        <div class="consumption-overview-card">
            <div class="consumption-metric-header">
                <div class="metric-block">
                    <span class="metric-label">Consumo Casa Totale</span>
                    <span class="metric-value-total">${totalW} <span class="unit">W</span></span>
                </div>
                <div class="metric-block">
                    <span class="metric-label">Tracciato da Smart IoT</span>
                    <span class="metric-value-monitored">${monW} <span class="unit">W (${monPct}%)</span></span>
                </div>
                <div class="metric-block">
                    <span class="metric-label">Carico Base / Non Tracciato</span>
                    <span class="metric-value-unmonitored">${unmonW} <span class="unit">W (${unmonPct}%)</span></span>
                </div>
            </div>

            <!-- BARRA RIPARTIZIONE MULTICOLORE -->
            <div class="consumption-split-bar-wrap">
                <div class="consumption-split-bar">
                    <div class="split-segment segment-monitored" style="width: ${monPct}%;" title="Tracciato da Prese e Apparecchi Smart: ${monW} W (${monPct}%)"></div>
                    <div class="split-segment segment-unmonitored" style="width: ${unmonPct}%;" title="Carico di Base e non tracciato: ${unmonW} W (${unmonPct}%)"></div>
                </div>
                <div class="split-legend">
                    <span class="legend-item"><span class="legend-dot dot-monitored"></span> Dispositivi Noti (${monW} W)</span>
                    <span class="legend-item"><span class="legend-dot dot-unmonitored"></span> Carico Base & Standby (${unmonW} W)</span>
                </div>
            </div>
        </div>

        <!-- LISTA CONSUMATORI ATTIVI -->
        <div class="consumers-section">
            <div class="section-title-wrap">
                <span class="section-title">⚡ Dispositivi Attivi (${activeList.length})</span>
                <span class="section-badge">${monW} W monitorati</span>
            </div>
            <div class="consumers-list">
                ${activeCardsHtml}
            </div>
        </div>

        <!-- CARICO DI BASE E NON MONITORATO -->
        <div class="unmonitored-info-box">
            <div class="unmonitored-icon">🏡</div>
            <div class="unmonitored-text">
                <strong>Carico di Base & Apparecchi Tradizionali: ${unmonW} W</strong>
                <p>Include il consumo continuo di fondo (frigoriferi o elettrodomestici senza presa smart, router Wi-Fi, luci di casa cablate e apparati in standby permanente).</p>
            </div>
        </div>

        <!-- LISTA DISPOSITIVI IN STANDBY -->
        ${standbyHtml}
    `;
}

async function toggleDeviceFromHouseModal(ecosystem, rawId, currentState) {
    const targetState = !currentState;
    try {
        let endpoint = '';
        let body = {};

        if (ecosystem === 'tuya') {
            endpoint = `/api/tuya/device/${rawId}/toggle`;
            body = { state: targetState };
        } else if (ecosystem === 'thinq') {
            endpoint = `/api/thinq/device/${rawId}/control`;
            body = { power: targetState };
        } else if (ecosystem === 'smartthings') {
            endpoint = `/api/smartthings/device/${rawId}/command`;
            body = { capability: 'switch', command: targetState ? 'on' : 'off' };
        } else if (ecosystem === 'homeassistant') {
            endpoint = `/api/tuya/device/${rawId}/toggle`;
            body = { state: targetState };
        }

        if (!endpoint) return;

        const resp = await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });

        if (resp.ok) {
            // Ricarica immediata della ripartizione sia nel modale che nella dashboard
            setTimeout(() => {
                fetchAndRenderHouseBreakdown(false);
                fetchAndRenderDashboardBreakdown(false);
            }, 400);
        }
    } catch (e) {
        console.warn('Errore toggle da modale consumi:', e);
    }
}

// =========================================================================
// GESTIONE SCHEDA CONSUMI INTEGRATA NEL TAB ENERGIA DELLA DASHBOARD
// =========================================================================

async function fetchAndRenderDashboardBreakdown(forceSpinner = false) {
    const listEl = document.getElementById('dash_active_consumers_list');
    const refreshBtn = document.getElementById('dash_breakdown_refresh_btn');
    if (!listEl) return;

    if (forceSpinner && (!listEl.children.length || listEl.querySelector('.modal-loading-placeholder'))) {
        listEl.innerHTML = `
            <div class="modal-loading-placeholder" style="padding: 1.5rem; text-align: center;">
                <div class="spinner"></div>
                <p style="margin-top: 0.5rem; color: var(--text-dim); font-size: 0.85rem;">Rilevamento assorbimenti carichi in tempo reale...</p>
            </div>
        `;
    }

    if (refreshBtn) refreshBtn.classList.add('loading');

    try {
        const resp = await fetch('/api/energy/house-breakdown');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        renderDashboardBreakdown(data);
    } catch (err) {
        console.error('Errore recupero ripartizione consumi dashboard:', err);
    } finally {
        if (refreshBtn) refreshBtn.classList.remove('loading');
    }
}

function renderDashboardBreakdown(d) {
    const totalW = Math.round(d.total_house_w || 0);
    const monW = Math.round(d.monitored_power_w || 0);
    const unmonW = Math.round(d.unmonitored_power_w || 0);
    const monPct = d.monitored_pct || 0;
    const unmonPct = d.unmonitored_pct || 0;
    const todayKwh = d.total_house_kwh || '0.0';

    // Aggiorna KPI in cima alla sezione
    const totalTop = document.getElementById('dash_breakdown_total_top');
    if (totalTop) totalTop.innerText = `${totalW} W`;

    const kpiTotalW = document.getElementById('dash_kpi_total_w');
    if (kpiTotalW) kpiTotalW.innerText = `${totalW} W`;

    const kpiTotalKwh = document.getElementById('dash_kpi_total_kwh');
    if (kpiTotalKwh) kpiTotalKwh.innerText = `Oggi: ${todayKwh} kWh`;

    const kpiMonW = document.getElementById('dash_kpi_monitored_w');
    if (kpiMonW) kpiMonW.innerText = `${monW} W`;

    const kpiMonPct = document.getElementById('dash_kpi_monitored_pct');
    if (kpiMonPct) kpiMonPct.innerText = `${monPct}% del totale`;

    const kpiUnmonW = document.getElementById('dash_kpi_unmonitored_w');
    if (kpiUnmonW) kpiUnmonW.innerText = `${unmonW} W`;

    const kpiUnmonPct = document.getElementById('dash_kpi_unmonitored_pct');
    if (kpiUnmonPct) kpiUnmonPct.innerText = `${unmonPct}% non monitorato`;

    // Aggiorna barre di ripartizione
    const progMon = document.getElementById('dash_prog_monitored');
    if (progMon) progMon.style.width = `${monPct}%`;

    const progUnmon = document.getElementById('dash_prog_unmonitored');
    if (progUnmon) progUnmon.style.width = `${unmonPct}%`;

    // Rendering lista consumatori attivi
    const listEl = document.getElementById('dash_active_consumers_list');
    if (!listEl) return;

    const activeList = d.active_consumers || [];

    if (activeList.length === 0) {
        listEl.innerHTML = `
            <div class="empty-consumers-box" style="padding: 1.5rem; text-align: center; background: rgba(255,255,255,0.02); border-radius: 10px; border: 1px dashed rgba(255,255,255,0.1);">
                <span class="empty-icon" style="font-size: 2rem;">🔌</span>
                <p style="margin: 0.5rem 0 0.25rem 0; font-weight: 600; color: #fff;">Nessun dispositivo smart con assorbimento elevato al momento.</p>
                <small style="color: var(--text-dim);">Il carico attuale di ${totalW} W corrisponde a utenze fisse e standby di base.</small>
            </div>
        `;
    } else {
        listEl.innerHTML = activeList.map(c => {
            const pW = c.power_w !== undefined ? Math.round(c.power_w * 10) / 10 : 0;
            const pct = c.percent_of_total || 0;

            let powerBadge = '';
            if (pW > 0) {
                powerBadge = `<span class="consumer-power-tag high-power">⚡ <strong>${pW}</strong> W</span>`;
            } else if (c.is_unmetered_active || (c.type === 'climate' && c.is_on)) {
                powerBadge = `<span class="consumer-power-tag running-climate" style="background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.3);">❄️ In Funzione (Totale Casa)</span>`;
            } else if (c.is_running) {
                powerBadge = `<span class="consumer-power-tag running-app">🫧 In Funzione</span>`;
            } else if (c.is_on) {
                powerBadge = `<span class="consumer-power-tag active-state">🟢 Acceso</span>`;
            }

            let telemetryLine = '';
            if (c.voltage_v || c.current_a) {
                telemetryLine = `<span class="consumer-va-chip">⚡ ${c.voltage_v || 230} V • ${c.current_a || 0} A</span>`;
            }

            let toggleBtn = '';
            if (c.can_toggle) {
                toggleBtn = `
                    <button type="button" class="consumer-toggle-btn ${c.is_on ? 'btn-turn-off' : 'btn-turn-on'}"
                            onclick="toggleDeviceFromHouseModal('${c.ecosystem}', '${c.raw_id}', ${c.is_on})"
                            title="${c.is_on ? 'Spegni dispositivo' : 'Accendi dispositivo'}">
                        ${c.is_on ? 'Spegni' : 'Accendi'}
                    </button>
                `;
            }

            return `
                <div class="consumer-card ${pW > 100 ? 'consumer-card-high' : ''}">
                    <div class="consumer-card-main">
                        <div class="consumer-icon-wrap">
                            <span class="consumer-icon">${c.icon || '🔌'}</span>
                        </div>
                        <div class="consumer-info">
                            <div class="consumer-title-row">
                                <span class="consumer-name">${escapeHtml(c.name)}</span>
                                ${powerBadge}
                            </div>
                            <div class="consumer-sub-row">
                                <span class="consumer-category">${escapeHtml(c.category_label || 'Dispositivo Smart')}</span>
                                <span class="consumer-status-desc">${c.status_text || ''}</span>
                            </div>
                            ${telemetryLine ? `<div class="consumer-telemetry-row">${telemetryLine}</div>` : ''}
                        </div>
                    </div>

                    ${pct > 0 ? `
                        <div class="consumer-meter-wrap">
                            <div class="consumer-meter-bar">
                                <div class="consumer-meter-fill" style="width: ${Math.min(100, Math.max(3, pct))}%;"></div>
                            </div>
                            <span class="consumer-meter-label">${pct}% del carico casa</span>
                        </div>
                    ` : ''}

                    ${toggleBtn ? `<div class="consumer-action-row">${toggleBtn}</div>` : ''}
                </div>
            `;
        }).join('');
    }
}

// =========================================================================
// GESTIONE WIDGET E MODALE PROTEZIONE CIVILE CALABRIA & DPC
// =========================================================================
let currentCpData = null;

function updateCivilProtectionWidget(cp) {
    if (!cp || cp.status !== 'success') return;
    currentCpData = cp;

    const card = document.getElementById('cp_alert_card');
    if (card && cp.today) {
        card.className = `cp-alert-card cp-border-${(cp.today.level || 'verde').toLowerCase()}`;
    }

    const zoneEl = document.getElementById('cp_zone_name');
    if (zoneEl && cp.zone_name) zoneEl.innerText = `📍 ${cp.zone_name}`;

    const dateEl = document.getElementById('cp_bulletin_date');
    if (dateEl && cp.bulletin_date_str) dateEl.innerText = `Bollettino del ${cp.bulletin_date_str}`;

    // Oggi
    const tBadge = document.getElementById('cp_today_badge');
    if (tBadge && cp.today) {
        tBadge.className = `status-pill ${cp.today.badge_class || 'badge-success'}`;
        tBadge.innerText = `${cp.today.icon || '🟢'} ${cp.today.label || 'Verde'}`;
    }
    const tDesc = document.getElementById('cp_today_desc');
    if (tDesc && cp.today) tDesc.innerText = cp.today.overall_text || 'Assenza di fenomeni significativi';

    // Domani
    const tomBadge = document.getElementById('cp_tomorrow_badge');
    if (tomBadge && cp.tomorrow) {
        tomBadge.className = `status-pill ${cp.tomorrow.badge_class || 'badge-success'}`;
        tomBadge.innerText = `${cp.tomorrow.icon || '🟢'} ${cp.tomorrow.label || 'Verde'}`;
    }
    const tomDesc = document.getElementById('cp_tomorrow_desc');
    if (tomDesc && cp.tomorrow) tomDesc.innerText = cp.tomorrow.overall_text || 'Assenza di fenomeni significativi';
}

function openCivilProtectionModal() {
    const backdrop = document.getElementById('cp-modal-backdrop');
    if (backdrop) {
        backdrop.classList.add('active');
        document.body.style.overflow = 'hidden';
    }
}

function closeCivilProtectionModal(e) {
    if (e && e.target && e.target.id !== 'cp-modal-backdrop') return;
    const backdrop = document.getElementById('cp-modal-backdrop');
    if (backdrop) {
        backdrop.classList.remove('active');
        document.body.style.overflow = '';
    }
}

function switchCpModalTab(tab) {
    const paneToday = document.getElementById('cp_tab_pane_today');
    const paneTomorrow = document.getElementById('cp_tab_pane_tomorrow');
    const btnToday = document.getElementById('cp_tab_btn_today');
    const btnTomorrow = document.getElementById('cp_tab_btn_tomorrow');

    if (tab === 'today') {
        if (paneToday) paneToday.style.display = 'block';
        if (paneTomorrow) paneTomorrow.style.display = 'none';
        if (btnToday) { btnToday.className = 'btn btn-sm btn-primary'; }
        if (btnTomorrow) { btnTomorrow.className = 'btn btn-sm btn-secondary'; }
    } else {
        if (paneToday) paneToday.style.display = 'none';
        if (paneTomorrow) paneTomorrow.style.display = 'block';
        if (btnToday) { btnToday.className = 'btn btn-sm btn-secondary'; }
        if (btnTomorrow) { btnTomorrow.className = 'btn btn-sm btn-primary'; }
    }
}

async function refreshCivilProtectionLive(showFeedback = false) {
    const refreshBtn = document.getElementById('cp-modal-refresh-btn');
    if (refreshBtn) {
        refreshBtn.disabled = true;
        refreshBtn.innerHTML = '<span>⏳</span> Aggiornamento...';
    }
    try {
        const res = await fetch('/api/civil_protection/refresh', { method: 'POST' });
        if (res.ok) {
            const data = await res.json();
            updateCivilProtectionWidget(data);
            if (showFeedback && typeof showToast === 'function') {
                showToast('Bollettino Protezione Civile aggiornato con successo!', 'success');
            }
        }
    } catch (e) {
        console.error('Errore refresh Protezione Civile:', e);
        if (showFeedback && typeof showToast === 'function') {
            showToast('Errore durante l\'aggiornamento del bollettino', 'error');
        }
    } finally {
        if (refreshBtn) {
            refreshBtn.disabled = false;
            refreshBtn.innerHTML = '<span>🔄</span> Aggiorna Bollettino';
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    initDashboardTabs();
    loadHealthHistoryOnStartup();
});





// ============================================================================
// ROSA DEI VENTI ANIMATA (tempo reale)
// ============================================================================
let windRoseTimer = null;
let windRoseBuilt = false;
const WIND_SVG_NS = 'http://www.w3.org/2000/svg';

function windSvgEl(tag, attrs, parent) {
    const el = document.createElementNS(WIND_SVG_NS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => el.setAttribute(k, v));
    if (parent) parent.appendChild(el);
    return el;
}

// Punto sulla rosa: 0° = Nord in alto, senso orario
function windPolar(deg, r) {
    const a = (deg - 90) * Math.PI / 180;
    return [r * Math.cos(a), r * Math.sin(a)];
}

// Colore per intensità (km/h), dalla brezza leggera alla burrasca
function windSpeedColor(kmh) {
    if (kmh < 6) return '#7dd3fc';
    if (kmh < 12) return '#38bdf8';
    if (kmh < 20) return '#34d399';
    if (kmh < 29) return '#a3e635';
    if (kmh < 39) return '#facc15';
    if (kmh < 50) return '#fb923c';
    if (kmh < 62) return '#f87171';
    return '#e879f9';
}

function windEscape(str) {
    return String(str == null ? '' : str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function buildWindRoseSkeleton(winds) {
    const svg = document.getElementById('wind-rose-svg');
    if (!svg) return;
    svg.innerHTML = '';
    windSvgEl('circle', { r: 104, class: 'wr-ring wr-ring-outer' }, svg);
    [78, 52, 26].forEach(r => windSvgEl('circle', { r, class: 'wr-ring' }, svg));
    windSvgEl('g', { id: 'wr-petals' }, svg);
    for (let i = 0; i < 16; i++) {
        const deg = i * 22.5;
        const major = i % 2 === 0;
        const [x1, y1] = windPolar(deg, major ? 92 : 98);
        const [x2, y2] = windPolar(deg, 104);
        windSvgEl('line', { x1, y1, x2, y2, class: major ? 'wr-tick wr-tick-major' : 'wr-tick' }, svg);
    }
    // Nomi dei venti e sigle
    (winds || []).forEach(w => {
        // Nord e Sud centrati; gli altri allineati verso l'esterno così non toccano l'anello
        const vertical = w.deg % 180 === 0;
        const [nx, ny] = windPolar(w.deg, vertical ? 118 : 110);
        const sinA = Math.sin(w.deg * Math.PI / 180);
        const anchor = vertical ? 'middle' : (sinA > 0 ? 'start' : 'end');
        const name = windSvgEl('text', { x: nx, y: ny, class: 'wr-name', 'text-anchor': anchor, 'dominant-baseline': 'central' }, svg);
        name.textContent = w.name;
        const [ax, ay] = windPolar(w.deg, 84);
        const abbr = windSvgEl('text', { x: ax, y: ay, class: 'wr-abbr', 'text-anchor': 'middle', 'dominant-baseline': 'central' }, svg);
        abbr.textContent = w.abbr;
    });
    windSvgEl('g', { id: 'wr-trail' }, svg);
    // Freccia: entra dal lato di provenienza e attraversa la rosa nel verso del vento
    const needle = windSvgEl('g', { id: 'wr-needle', class: 'wr-needle' }, svg);
    const wobble = windSvgEl('g', { id: 'wr-wobble', class: 'wr-wobble' }, needle);
    // Linea di flusso interrotta al cerchio centrale per non coprire la velocità
    windSvgEl('line', { x1: 0, y1: -92, x2: 0, y2: -28, class: 'wr-flow' }, wobble);
    windSvgEl('line', { x1: 0, y1: 28, x2: 0, y2: 86, class: 'wr-flow' }, wobble);
    windSvgEl('path', { d: 'M0,-82 L-10,-104 L10,-104 Z', class: 'wr-pointer' }, wobble);
    windSvgEl('path', { d: 'M0,96 L-8,79 L0,84 L8,79 Z', class: 'wr-tail' }, wobble);
    windSvgEl('circle', { r: 25, class: 'wr-center' }, svg);
    const spd = windSvgEl('text', { id: 'wr-speed', y: -3, class: 'wr-speed', 'text-anchor': 'middle', 'dominant-baseline': 'central' }, svg);
    spd.textContent = '--';
    const unit = windSvgEl('text', { y: 14, class: 'wr-unit', 'text-anchor': 'middle' }, svg);
    unit.textContent = 'km/h';
    windRoseBuilt = true;
}

function renderWindRose(data) {
    if (!data) return;
    if (!windRoseBuilt) buildWindRoseSkeleton(data.winds);
    const cur = data.current || {};
    const rose = data.rose || {};
    const name = cur.name || {};
    const spd = Number(cur.speed_kmh || 0);
    const gust = Number(cur.gust_kmh || 0);
    const calm = !!name.calm || cur.deg === null || cur.deg === undefined;

    // Petali: da dove ha soffiato il vento nelle ultime 24 ore
    const petals = document.getElementById('wr-petals');
    if (petals && rose.sectors) {
        petals.innerHTML = '';
        rose.sectors.forEach(sec => {
            if (!sec.rel || sec.freq_pct < 1) return;   // direzioni sporadiche: non disegnate
            // Spicchio ad anello: parte dal bordo del cerchio centrale (r=27)
            const r0 = 27, len = r0 + 6 + sec.rel * 48;
            const [x1, y1] = windPolar(sec.deg - 9, len);
            const [x2, y2] = windPolar(sec.deg + 9, len);
            const [x3, y3] = windPolar(sec.deg + 9, r0);
            const [x4, y4] = windPolar(sec.deg - 9, r0);
            const f = v => v.toFixed(1);
            const petal = windSvgEl('path', {
                d: `M${f(x4)},${f(y4)} L${f(x1)},${f(y1)} A${f(len)},${f(len)} 0 0,1 ${f(x2)},${f(y2)} L${f(x3)},${f(y3)} A${r0},${r0} 0 0,0 ${f(x4)},${f(y4)} Z`,
                class: 'wr-petal', style: `fill:${windSpeedColor(sec.avg_speed)}`
            }, petals);
            windSvgEl('title', {}, petal).textContent =
                `${sec.freq_pct}% del tempo • media ${sec.avg_speed} km/h • raffica max ${sec.gust_max} km/h`;
        });
    }

    // Scia dell'ultima ora
    const trail = document.getElementById('wr-trail');
    if (trail && rose.trail) {
        trail.innerHTML = '';
        rose.trail.forEach(t => {
            const [x, y] = windPolar(t.deg, 98);
            windSvgEl('circle', {
                cx: x.toFixed(1), cy: y.toFixed(1), r: 3.2, class: 'wr-trail-dot',
                style: `opacity:${(1 - Math.min(60, t.age_min) / 75).toFixed(2)}`
            }, trail);
        });
    }

    // Freccia animata: rotazione fluida (percorso più breve), oscillazione proporzionale
    // alle raffiche, flusso più veloce quando il vento è forte
    const needle = document.getElementById('wr-needle');
    const wobble = document.getElementById('wr-wobble');
    if (needle) {
        needle.classList.toggle('wr-calm', calm);
        if (!calm) {
            const prev = needle.dataset.deg !== undefined ? Number(needle.dataset.deg) : Number(cur.deg);
            const delta = ((Number(cur.deg) - prev) % 360 + 540) % 360 - 180;
            const target = prev + delta;
            needle.dataset.deg = target;
            needle.style.transform = `rotate(${target}deg)`;
        }
    }
    if (wobble) {
        const amp = Math.max(1.5, Math.min(14, (gust - spd) * 0.8));
        wobble.style.setProperty('--wr-amp', amp + 'deg');
        wobble.style.setProperty('--wr-flow-speed', Math.max(0.35, 2.2 - spd / 25).toFixed(2) + 's');
    }
    const speedEl = document.getElementById('wr-speed');
    if (speedEl) speedEl.textContent = calm ? '0' : String(Math.round(spd * 10) / 10);

    document.querySelectorAll('#wind-rose-svg .wr-name').forEach(el => {
        el.classList.toggle('wr-name-active', !calm && el.textContent === name.name);
    });

    const bf = cur.beaufort || {};
    const now = document.getElementById('wind-rose-now');
    if (now) {
        const dom = rose.dominant ? rose.dominant.name : '--';
        const title = calm ? '🍃 Calma' : windEscape(name.name);
        const sub = calm ? '' : `${windEscape(name.from)} • ${Math.round(cur.deg)}°`;
        now.innerHTML = `
            <div class="wr-now-name">${title}<span>${sub}</span></div>
            <div class="wr-now-desc">${windEscape(name.desc)}</div>
            <div class="wr-now-stats">
                <div><span>Vento</span><strong>${calm ? 0 : spd} km/h</strong></div>
                <div><span>Raffica</span><strong>${gust || '--'} km/h</strong></div>
                <div><span>Max oggi</span><strong>${cur.max_gust_today_kmh ?? '--'} km/h</strong></div>
                <div><span>Beaufort</span><strong>${bf.grade ?? '--'} • ${windEscape(bf.label || '')}</strong></div>
            </div>
            <div class="wr-now-24h">Ultime 24 ore: prevalente <strong>${windEscape(dom)}</strong> • calma ${rose.calm_pct ?? 0}% del tempo</div>`;
    }
    guideCurrent.wind = calm ? null : name.name;
    guideCurrent.beaufort = (bf.grade ?? null);
    const list = document.getElementById('wind-rose-winds');
    if (list && data.winds) {
        list.innerHTML = data.winds.map(w =>
            `<span class="wr-chip ${!calm && w.name === name.name ? 'active' : ''}" title="${windEscape(w.desc)}"><b>${w.abbr}</b> ${windEscape(w.name)}</span>`
        ).join('');
    }
    const ticker = document.getElementById('wind-rose-ticker');
    if (ticker && cur.timestamp) {
        const t = new Date(cur.timestamp);
        if (!isNaN(t)) ticker.textContent = 'Live • ultimo dato alle ' + t.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    }
}

async function refreshWindRose() {
    try {
        const res = await fetch('/api/wind/rose?hours=24', { credentials: 'include' });
        if (!res.ok) return;
        renderWindRose(await res.json());
    } catch (e) {
        console.warn('Rosa dei venti non aggiornata:', e);
    }
}

function openWindRose() {
    const backdrop = document.getElementById('wind-rose-backdrop');
    if (!backdrop) return;
    backdrop.classList.add('show');
    document.body.style.overflow = 'hidden';
    refreshWindRose();
    if (windRoseTimer) clearInterval(windRoseTimer);
    windRoseTimer = setInterval(refreshWindRose, 5000);
}

function closeWindRose(e) {
    if (e && e.target !== document.getElementById('wind-rose-backdrop')) return;
    const backdrop = document.getElementById('wind-rose-backdrop');
    if (backdrop) backdrop.classList.remove('show');
    document.body.style.overflow = '';
    if (windRoseTimer) { clearInterval(windRoseTimer); windRoseTimer = null; }
}

document.addEventListener('keydown', (ev) => {
    const bd = document.getElementById('wind-rose-backdrop');
    if (ev.key === 'Escape' && bd && bd.classList.contains('show')) closeWindRose();
});

// ============================================================================
// MARE: finestra di dettaglio (onde, mare lungo, acqua, previsione 72 ore)
// ============================================================================
let seaModalTimer = null;

function seaEscape(str) {
    return String(str == null ? '' : str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function seaFmt(v, digits, unit) {
    if (v === null || v === undefined || isNaN(Number(v))) return '--';
    return Number(v).toFixed(digits).replace('.', ',') + (unit ? ' ' + unit : '');
}

// Colore per stato del mare (scala Douglas)
function seaGradeColor(grade) {
    return ['#38bdf8', '#38bdf8', '#22c55e', '#eab308', '#f97316', '#ef4444', '#dc2626', '#a21caf', '#7e22ce', '#581c87'][Math.max(0, Math.min(9, grade || 0))];
}

function seaChartSvg(hours) {
    if (!hours || !hours.length) return '';
    const W = 340, H = 150, top = 12, base = 118, left = 26, right = 6;
    const maxWave = Math.max(1.0, ...hours.map(h => h.wave_m)) * 1.1;
    const n = hours.length;
    const bw = (W - left - right) / n;
    const y = v => base - (v / maxWave) * (base - top);
    let out = `<svg class="sea-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Altezza delle onde nelle prossime 72 ore">`;
    // griglia
    const step = maxWave > 3 ? 1 : 0.5;
    for (let v = step; v < maxWave; v += step) {
        out += `<line class="sea-grid" x1="${left}" x2="${W - right}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/>`;
        out += `<text class="sea-axis" x="${left - 4}" y="${(y(v) + 3).toFixed(1)}" text-anchor="end">${String(v).replace('.', ',')}</text>`;
    }
    out += `<text class="sea-axis" x="${left - 4}" y="${top - 2}" text-anchor="end">m</text>`;
    // barre colorate per stato del mare
    hours.forEach((h, i) => {
        const x = left + i * bw;
        const yy = y(h.wave_m);
        const g = h.wave_m <= 0.1 ? 1 : h.wave_m <= 0.5 ? 2 : h.wave_m <= 1.25 ? 3 : h.wave_m <= 2.5 ? 4 : h.wave_m <= 4 ? 5 : 6;
        out += `<rect x="${(x + 0.3).toFixed(1)}" y="${yy.toFixed(1)}" width="${Math.max(0.8, bw - 0.6).toFixed(1)}" height="${(base - yy).toFixed(1)}" style="fill:${seaGradeColor(g)}" class="sea-bar"><title>${seaEscape(h.day_short)} ${h.hour_label}: ${seaFmt(h.wave_m, 2, 'm')}</title></rect>`;
        // separatore di giorno e etichetta
        if (h.hour_label === '00:00' || i === 0) {
            if (i > 0) out += `<line class="sea-day-sep" x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${top}" y2="${base + 4}"/>`;
            out += `<text class="sea-axis sea-day" x="${(x + 3).toFixed(1)}" y="${base + 16}">${seaEscape(h.day_short)}</text>`;
        }
        if (h.hour_label === '12:00') {
            out += `<text class="sea-axis" x="${(x + bw / 2).toFixed(1)}" y="${base + 30}" text-anchor="middle">12</text>`;
        }
    });
    out += `<line class="sea-base" x1="${left}" x2="${W - right}" y1="${base}" y2="${base}"/>`;
    out += '</svg>';
    return out;
}

function renderSeaModal(d) {
    const body = document.getElementById('sea-modal-body');
    if (!body) return;
    if (!d || d.available === false) {
        body.innerHTML = '<p style="padding:1rem;">Dati del mare non disponibili in questo momento.</p>';
        return;
    }
    const c = d.current || {};
    const st = c.state || {};
    guideCurrent.sea = (st.grade ?? null);
    const adv = d.advice || {};
    const meta = document.getElementById('sea-modal-meta');
    if (meta) meta.textContent = d.name || 'Mare';
    const lvl = l => ({ ok: '🟢', attenzione: '🟡', freddo: '🔵', no: '🔴' }[l] || '⚪');
    const sw = d.station_wind;
    const days = (d.daily || []).map(x => `
        <div class="sea-day-card">
            <span class="sea-day-name">${seaEscape(x.day)}</span>
            <strong style="color:${seaGradeColor(x.state.grade)}">${seaFmt(x.wave_max, 1, 'm')}</strong>
            <span>${seaEscape(x.state.label)}</span>
            <small>da ${seaEscape(x.dir_name)}</small>
        </div>`).join('');

    body.innerHTML = `
        <div class="sea-hero" style="--sea-color:${seaGradeColor(st.grade)}">
            <div class="sea-hero-state">
                <span class="sea-hero-grade">Douglas ${st.grade ?? '--'}</span>
                <strong>${seaEscape(st.label)}</strong>
                <span>${seaEscape(st.desc)}</span>
            </div>
            <div class="sea-hero-wave">${seaFmt(c.wave_m, 1)}<small> m</small></div>
        </div>
        <div class="sea-metrics">
            <div><span>Onde da</span><strong>${seaEscape(c.wave_from)}</strong><small>${c.wave_dir != null ? Math.round(c.wave_dir) + '°' : ''}</small></div>
            <div><span>Periodo</span><strong>${seaFmt(c.wave_period_s, 1, 's')}</strong><small>tra un'onda e l'altra</small></div>
            <div><span>Mare lungo</span><strong>${seaFmt(c.swell_m, 1, 'm')}</strong><small>da ${seaEscape(c.swell_from)}</small></div>
            <div><span>Acqua</span><strong>${seaFmt(c.sst_c, 1, '°C')}</strong><small>superficie</small></div>
            <div><span>Vento ora</span><strong>${sw ? seaEscape(sw.name) : '--'}</strong><small>dalla tua stazione</small></div>
            <div><span>Picco 72 h</span><strong>${seaFmt(d.peak && d.peak.wave_m, 1, 'm')}</strong><small>${seaEscape(d.peak && d.peak.when)}</small></div>
        </div>
        <div class="sea-advice">
            <div>${lvl(adv.boat_level)} <b>Barca:</b> ${seaEscape(adv.boat)}</div>
            <div>${lvl(adv.swim_level)} <b>Bagno:</b> ${seaEscape(adv.swim)}</div>
        </div>
        <h4 class="sea-section-title">Altezza delle onde, prossime 72 ore</h4>
        ${seaChartSvg(d.hourly)}
        <div class="sea-days">${days}</div>
        <p class="sea-note">Dati del modello marino ${seaEscape(d.source)}${d.grid_distance_km != null ? ` (punto di calcolo a circa ${seaFmt(d.grid_distance_km, 0, 'km')} dalla stazione)` : ''}: valori indicativi, vicino a riva le onde possono essere diverse. Il "mare lungo" è l'onda arrivata da lontano, non generata dal vento locale.</p>`;
    const ticker = document.getElementById('sea-modal-ticker');
    if (ticker && d.fetched_at) ticker.textContent = 'Modello marino aggiornato alle ' + d.fetched_at;
}

async function refreshSeaModal() {
    try {
        const res = await fetch('/api/marine', { credentials: 'include' });
        renderSeaModal(await res.json());
    } catch (e) {
        console.warn('Dati del mare non aggiornati:', e);
    }
}

function openSeaModal() {
    const backdrop = document.getElementById('sea-modal-backdrop');
    if (!backdrop) return;
    backdrop.classList.add('show');
    document.body.style.overflow = 'hidden';
    refreshSeaModal();
    if (seaModalTimer) clearInterval(seaModalTimer);
    seaModalTimer = setInterval(refreshSeaModal, 5 * 60 * 1000);
}

function closeSeaModal(e) {
    if (e && e.target !== document.getElementById('sea-modal-backdrop')) return;
    const backdrop = document.getElementById('sea-modal-backdrop');
    if (backdrop) backdrop.classList.remove('show');
    document.body.style.overflow = '';
    if (seaModalTimer) { clearInterval(seaModalTimer); seaModalTimer = null; }
}

document.addEventListener('keydown', (ev) => {
    const bd = document.getElementById('sea-modal-backdrop');
    if (ev.key === 'Escape' && bd && bd.classList.contains('show')) closeSeaModal();
});

// ============================================================================
// GUIDA VENTI E MARE (pulsante "?"): evidenzia il vento e lo stato del mare di adesso
// ============================================================================
const guideCurrent = { wind: null, beaufort: null, sea: null };

function showGuideTab(tab) {
    document.querySelectorAll('#guide-backdrop .guide-tab').forEach(b => {
        const on = b.dataset.guideTab === tab;
        b.classList.toggle('active', on);
        b.setAttribute('aria-selected', String(on));
    });
    document.querySelectorAll('#guide-backdrop .guide-pane').forEach(p => { p.hidden = p.dataset.guidePane !== tab; });
    const body = document.querySelector('#guide-backdrop .guide-body');
    if (body) body.scrollTop = 0;
}

function openWeatherGuide(tab) {
    const bd = document.getElementById('guide-backdrop');
    if (!bd) return;
    bd.querySelectorAll('[data-wind]').forEach(el => el.classList.toggle('is-now', el.dataset.wind === guideCurrent.wind));
    bd.querySelectorAll('[data-beaufort]').forEach(el => el.classList.toggle('is-now', guideCurrent.beaufort !== null && Number(el.dataset.beaufort) === guideCurrent.beaufort));
    bd.querySelectorAll('[data-sea-grade]').forEach(el => el.classList.toggle('is-now', guideCurrent.sea !== null && Number(el.dataset.seaGrade) === guideCurrent.sea));
    showGuideTab(tab || 'venti');
    bd.classList.add('show');
    document.body.style.overflow = 'hidden';
    const now = bd.querySelector('.guide-pane:not([hidden]) .is-now');
    if (now) setTimeout(() => now.scrollIntoView({ block: 'center', behavior: 'smooth' }), 150);
}

function closeWeatherGuide(e) {
    if (e && e.target !== document.getElementById('guide-backdrop')) return;
    const bd = document.getElementById('guide-backdrop');
    if (bd) bd.classList.remove('show');
    // Se sotto è ancora aperta la rosa dei venti o il mare, la pagina resta bloccata
    if (!document.querySelector('.device-modal-backdrop.show')) document.body.style.overflow = '';
}

document.addEventListener('keydown', (ev) => {
    const bd = document.getElementById('guide-backdrop');
    if (ev.key === 'Escape' && bd && bd.classList.contains('show')) { ev.stopImmediatePropagation(); closeWeatherGuide(); }
}, true);

// ============================================================================
// PREVISIONE DI UN GIORNO ORA PER ORA (finestra stile app meteo + striscia oraria in Home)
// ============================================================================
const dayForecastCache = {};
let dayForecastSelected = null;
let hourlyStripOriginal = null;

function dayEsc(str) {
    return String(str == null ? '' : str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function dayNum(v, d) {
    if (v === null || v === undefined || isNaN(Number(v))) return '--';
    return Number(v).toFixed(d === undefined ? 0 : d).replace('.', ',');
}

async function loadDayForecast(date) {
    if (dayForecastCache[date] && Date.now() - dayForecastCache[date].t < 5 * 60 * 1000) return dayForecastCache[date].d;
    const res = await fetch('/api/forecast/day?date=' + encodeURIComponent(date), { credentials: 'include' });
    const data = await res.json();
    if (!res.ok || data.available === false) throw new Error(data.message || 'Previsione non disponibile');
    dayForecastCache[date] = { t: Date.now(), d: data };
    return data;
}

// Casella oraria della Home (stessa struttura del template)
function hourlyPillHtml(h, label) {
    let rain;
    if (h.observed_rain) {
        rain = `<span class="hourly-rain" style="font-weight: 700;">💧 in corso</span><span class="hourly-rain-label">${dayEsc(h.rain_label)}</span>`;
    } else if (h.observed_dry) {
        rain = '<span class="hourly-rain-dry">asciutto</span>';
    } else if (h.rain_prob_pct >= 20 || h.rain_mm >= 0.2) {
        rain = `<span class="hourly-rain">💧 ${h.rain_prob_pct}%${h.models_disagree ? '?' : ''}</span>` +
            (h.rain_mm >= 0.1 ? `<span class="hourly-rain-label">${dayEsc(h.rain_label)}</span>` : '');
    } else {
        rain = `<span class="hourly-rain-dry">💧 ${h.rain_prob_pct}%</span>`;
    }
    const title = `${h.condition} • Pioggia ${h.rain_period_start_label}-${h.hour_label}: ${h.rain_prob_pct}% (${h.rain_mm} mm) • Vento ${h.wind_dir_name} ${h.wind_kmh} km/h`;
    return `<div class="hourly-pill" title="${dayEsc(title)}">
        <span class="hourly-time">${dayEsc(label || h.hour_label)}</span>
        <span class="hourly-icon">${h.icon}</span>
        <span class="hourly-temp">${h.temp_c}°C</span>${rain}</div>`;
}

function showHourlyForDay(detail) {
    const box = document.getElementById('hourly_scroll_container');
    const label = document.getElementById('hourly_strip_label');
    const reset = document.getElementById('hourly_reset_btn');
    if (!box || !detail) return;
    if (hourlyStripOriginal === null) hourlyStripOriginal = { html: box.innerHTML, label: label ? label.innerHTML : '' };
    const isToday = detail.days && detail.days[0] && detail.days[0].date === detail.date;
    if (isToday) { resetHourlyStrip(); return; }
    box.innerHTML = detail.hours.map(h => hourlyPillHtml(h)).join('');
    box.scrollLeft = 0;
    if (label) label.innerHTML = `🕒 ${dayEsc(detail.day.day_name)} ${dayEsc(detail.day.formatted_date)} • ora per ora`;
    if (reset) reset.hidden = false;
}

function resetHourlyStrip() {
    const box = document.getElementById('hourly_scroll_container');
    const label = document.getElementById('hourly_strip_label');
    const reset = document.getElementById('hourly_reset_btn');
    if (hourlyStripOriginal && box) {
        box.innerHTML = hourlyStripOriginal.html;
        if (label) label.innerHTML = hourlyStripOriginal.label;
    }
    if (reset) reset.hidden = true;
    const first = document.querySelector('#forecast_7day_grid .forecast-day-card');
    if (first) markSelectedDay(first.dataset.date);
}

function markSelectedDay(date) {
    dayForecastSelected = date;
    document.querySelectorAll('#forecast_7day_grid .forecast-day-card').forEach(c => c.classList.toggle('is-selected', c.dataset.date === date));
    document.querySelectorAll('#day-modal-tabs .day-tab').forEach(t => {
        const on = t.dataset.date === date;
        t.classList.toggle('active', on);
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        if (on) t.scrollIntoView({ block: 'nearest', inline: 'center' });
    });
}

// Grafico stile app meteo: icone, curva della temperatura, barre della pioggia, vento
function dayChartSvg(hours) {
    const n = hours.length;
    if (!n) return '';
    // Righe: ora (14), icona (38), temperatura (62-118), pioggia (146-176, % a 189), vento (etichetta 205, valore 218, freccia 230)
    const colW = 34, W = n * colW, H = 240;
    const tTop = 62, tBot = 118, rTop = 146, rBot = 176;
    const temps = hours.map(h => h.temp_c).filter(v => v !== null && v !== undefined);
    const tMax = Math.max(...temps), tMin = Math.min(...temps);
    const span = Math.max(4, tMax - tMin);
    const ty = v => tBot - ((v - tMin) / span) * (tBot - tTop);
    const cx = i => i * colW + colW / 2;
    const rainMax = Math.max(2, ...hours.map(h => h.rain_mm || 0));

    let pts = hours.map((h, i) => [cx(i), ty(h.temp_c)]);
    let line = 'M' + pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' L');
    let area = line + ` L${cx(n - 1)},${tBot + 8} L${cx(0)},${tBot + 8} Z`;
    let out = `<svg class="day-chart" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Temperatura e pioggia ora per ora">`;
    out += `<defs><linearGradient id="dayTempFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" class="day-temp-stop-top"/><stop offset="100%" class="day-temp-stop-bottom"/></linearGradient></defs>`;
    // colonne: passato oscurato, ora attuale evidenziata
    hours.forEach((h, i) => {
        if (h.is_now) out += `<rect class="day-now-col" x="${i * colW}" y="0" width="${colW}" height="${H}" rx="8"/>`;
        else if (h.past) out += `<rect class="day-past-col" x="${i * colW}" y="0" width="${colW}" height="${H}"/>`;
    });
    out += `<path class="day-temp-area" d="${area}"/><path class="day-temp-line" d="${line}"/>`;
    hours.forEach((h, i) => {
        const x = cx(i);
        out += `<text class="day-hour" x="${x}" y="14" text-anchor="middle">${h.is_now ? 'Ora' : h.hour_label.slice(0, 2)}</text>`;
        out += `<text class="day-icon" x="${x}" y="38" text-anchor="middle" dominant-baseline="central">${h.icon}</text>`;
        out += `<circle class="day-temp-dot" cx="${x}" cy="${ty(h.temp_c).toFixed(1)}" r="2.6"/>`;
        out += `<text class="day-temp-txt" x="${x}" y="${(ty(h.temp_c) - 8).toFixed(1)}" text-anchor="middle">${Math.round(h.temp_c)}°</text>`;
        // pioggia: barra proporzionale ai mm, percentuale sotto
        const rh = Math.min(1, (h.rain_mm || 0) / rainMax) * (rBot - rTop);
        out += `<rect class="day-rain-track" x="${x - 6}" y="${rTop}" width="12" height="${rBot - rTop}" rx="3"/>`;
        if (rh > 0) out += `<rect class="day-rain-bar" x="${x - 6}" y="${(rBot - rh).toFixed(1)}" width="12" height="${rh.toFixed(1)}" rx="3"/>`;
        out += `<text class="day-rain-txt${h.rain_prob_pct >= 30 ? ' strong' : ''}" x="${x}" y="${rBot + 13}" text-anchor="middle">${h.rain_prob_pct}%</text>`;
        // vento: freccia nel verso in cui soffia + velocità
        if (h.wind_dir_deg !== null && h.wind_dir_deg !== undefined) {
            out += `<g transform="translate(${x},230) rotate(${(h.wind_dir_deg + 180) % 360})"><path class="day-wind-arrow" d="M0,-5 L3.5,3 L0,1.2 L-3.5,3 Z"/></g>`;
        }
        out += `<text class="day-wind-txt" x="${x}" y="218" text-anchor="middle">${Math.round(h.wind_kmh)}</text>`;
    });
    out += `<text class="day-row-label" x="4" y="${rTop - 4}">Pioggia</text>`;
    out += `<text class="day-row-label" x="4" y="205">Vento km/h</text>`;
    out += '</svg>';
    return out;
}

// Fenomeni particolari previsti per quel giorno (gelo, caldo, vento, temporali...)
function dayHazardsHtml(day) {
    const list = day.hazards || [];
    if (!list.length) return '';
    return '<div class="day-hazards">' + list.map(h => `
        <div class="day-hazard hz-${dayEsc(h.level_class)}">
            <span class="day-hazard-icon">${dayEsc(h.icon)}</span>
            <span class="day-hazard-text"><strong>${dayEsc(h.title)}</strong><small>${dayEsc(h.detail)}</small></span>
            <span class="day-hazard-level">${dayEsc(h.level_label)}</span>
        </div>`).join('') + '</div>';
}

// Quanto è sicura la previsione (scenari ICON ed ECMWF) e media del periodo per quel giorno
function dayReliabilityHtml(day) {
    const e = day.ensemble, n = day.normal;
    if (!e && !n) return '';
    let html = '<div class="day-reliab">';
    if (e) {
        html += `<div class="day-reliab-head"><span class="forecast-reliab rel-${dayEsc(e.level)}">${dayEsc(e.label)}</span><span>${dayEsc(e.rain_text)}</span></div>
            <div class="day-reliab-grid">
                <div><span>Pioggia</span><strong>${e.rain_pct}%</strong><small>degli scenari${e.rain_pct >= 20 ? ` • fino a ${dayNum(e.rain_high_mm, 0)} mm` : ''}</small></div>
                <div><span>Massima</span><strong>${e.tmax_low}°–${e.tmax_high}°</strong><small>forbice probabile</small></div>
                ${e.tmin_low != null ? `<div><span>Minima</span><strong>${e.tmin_low}°–${e.tmin_high}°</strong><small>forbice probabile</small></div>` : ''}
            </div>`;
    }
    if (n && n.tmax != null) {
        const dm = day.temp_max != null ? day.temp_max - n.tmax : null;
        const cls = dm == null ? 'ok' : (dm >= 1 ? 'warm' : (dm <= -1 ? 'cold' : 'ok'));
        html += `<p class="day-normal">📅 Media del periodo: massima ${Math.round(n.tmax)}°, minima ${Math.round(n.tmin)}°${dm != null ? ` • prevista <em class="cc-diff ${cls}">${(dm >= 0 ? '+' : '') + dayNum(dm, 1)}°</em>` : ''}</p>`;
    }
    if (e) html += `<p class="day-reliab-note">Calcolata da ${e.members} scenari dei modelli ICON ed ECMWF: più sono d'accordo, più la previsione è sicura.</p>`;
    return html + '</div>';
}

function renderDayForecast(d) {
    const body = document.getElementById('day-modal-body');
    if (!body) return;
    const day = d.day, st = d.stats || {};
    document.getElementById('day-modal-title').textContent = `${day.day_name} ${day.formatted_date}`;
    document.getElementById('day-modal-meta').textContent = day.condition;
    document.getElementById('day-modal-icon').textContent = day.icon;
    const tabs = document.getElementById('day-modal-tabs');
    if (tabs) {
        tabs.innerHTML = d.days.map(x => `<button type="button" role="tab" class="day-tab" data-date="${x.date}" onclick="openDayForecast('${x.date}', true)">
            <span>${dayEsc(x.day_name.length > 7 ? x.day_name.slice(0, 3) : x.day_name)}</span><b>${x.icon}</b><small>${Math.round(x.temp_max)}° <i>${Math.round(x.temp_min)}°</i></small></button>`).join('');
    }
    const list = d.hours.filter(h => !h.past).map(h => `
        <div class="day-row${h.is_now ? ' now' : ''}">
            <span class="day-row-hour">${h.is_now ? 'Ora' : h.hour_label}</span>
            <span class="day-row-icon">${h.icon}</span>
            <span class="day-row-temp">${dayNum(h.temp_c)}°<small>perc. ${dayNum(h.apparent_temp_c)}°</small></span>
            <span class="day-row-rain">${h.observed_rain ? '💧 in corso' : (h.observed_dry ? 'asciutto' : `💧 ${h.rain_prob_pct}%`)}<small>${h.rain_mm >= 0.1 ? dayNum(h.rain_mm, 1) + ' mm • ' + dayEsc(h.rain_label) : (h.observed_dry ? 'stazione' : 'asciutto')}</small></span>
            <span class="day-row-wind">${dayEsc(h.wind_dir_name)}<small>${dayNum(h.wind_kmh)}${h.wind_gust_kmh ? '–' + dayNum(h.wind_gust_kmh) : ''} km/h</small></span>
        </div>`).join('');
    body.innerHTML = `
        <div class="day-head">
            <div class="day-head-icon">${day.icon}</div>
            <div class="day-head-temps"><strong>${dayNum(day.temp_max)}°</strong><span>${dayNum(day.temp_min)}°</span></div>
            <p class="day-summary">${dayEsc(d.summary)}</p>
        </div>
        ${dayHazardsHtml(day)}
        ${dayReliabilityHtml(day)}
        <div class="day-chart-scroll">${dayChartSvg(d.hours)}</div>
        <div class="day-stats">
            <div><span>🌅 Alba</span><strong>${dayEsc(st.sunrise)}</strong></div>
            <div><span>🌇 Tramonto</span><strong>${dayEsc(st.sunset)}</strong></div>
            <div><span>💧 Pioggia</span><strong>${dayNum(st.rain_total_mm, 1)} mm</strong><small>max ${st.rain_prob_max}%</small></div>
            <div><span>💨 Raffica max</span><strong>${st.gust_max ? dayNum(st.gust_max.value) + ' km/h' : '--'}</strong><small>${st.gust_max ? dayEsc(st.gust_max.dir) + ' alle ' + st.gust_max.at : ''}</small></div>
            <div><span>🌡️ Max / Min</span><strong>${st.temp_max ? dayNum(st.temp_max.value, 1) : '--'}° / ${st.temp_min ? dayNum(st.temp_min.value, 1) : '--'}°</strong><small>${st.temp_max ? 'alle ' + st.temp_max.at : ''}</small></div>
            <div><span>💦 Umidità</span><strong>${st.humidity_min ?? '--'}–${st.humidity_max ?? '--'}%</strong></div>
        </div>
        <h4 class="day-section-title">Ora per ora</h4>
        <div class="day-list">${list || '<p class="day-empty">Nessuna ora rimanente per oggi.</p>'}</div>`;
    const sc = body.querySelector('.day-chart-scroll');
    const nowIdx = d.hours.findIndex(h => h.is_now);
    if (sc && nowIdx > 0) sc.scrollLeft = Math.max(0, nowIdx * 34 - 40);
    body.scrollTop = 0;
    const ticker = document.getElementById('day-modal-ticker');
    if (ticker) ticker.textContent = (d.source || 'Previsione') + (d.fetched_at ? ' • aggiornata ' + d.fetched_at.slice(11, 16) : '');
}

async function openDayForecast(date, fromTabs) {
    const backdrop = document.getElementById('day-modal-backdrop');
    if (!backdrop || !date) return;
    if (!backdrop.classList.contains('show')) {
        backdrop.classList.add('show');
        document.body.style.overflow = 'hidden';
    }
    markSelectedDay(date);
    if (!dayForecastCache[date]) {
        const body = document.getElementById('day-modal-body');
        if (body && !fromTabs) body.innerHTML = '<div class="modal-loading-placeholder"><div class="spinner"></div><p>Carico la previsione ora per ora...</p></div>';
    }
    try {
        const d = await loadDayForecast(date);
        if (dayForecastSelected !== date) return;   // nel frattempo è stato scelto un altro giorno
        renderDayForecast(d);
        markSelectedDay(date);
        showHourlyForDay(d);
    } catch (e) {
        const body = document.getElementById('day-modal-body');
        if (body) body.innerHTML = `<p style="padding:1rem;">${dayEsc(e.message)}</p>`;
    }
}

function closeDayForecast(e) {
    if (e && e.target !== document.getElementById('day-modal-backdrop')) return;
    const backdrop = document.getElementById('day-modal-backdrop');
    if (backdrop) backdrop.classList.remove('show');
    document.body.style.overflow = '';
}

document.addEventListener('keydown', (ev) => {
    const bd = document.getElementById('day-modal-backdrop');
    if (!bd || !bd.classList.contains('show')) return;
    if (ev.key === 'Escape') closeDayForecast();
    if (ev.key === 'ArrowRight' || ev.key === 'ArrowLeft') {
        const tabs = [...document.querySelectorAll('#day-modal-tabs .day-tab')];
        const i = tabs.findIndex(t => t.dataset.date === dayForecastSelected);
        const next = tabs[i + (ev.key === 'ArrowRight' ? 1 : -1)];
        if (next) openDayForecast(next.dataset.date, true);
    }
});

// ---------------------------------------------------------------------------
// Swipe a sinistra/destra per passare alla pagina accanto nel menu in basso
// ---------------------------------------------------------------------------
(function initPageSwipe() {
    const nav = document.getElementById('app-tabs');
    if (!nav) return;
    const tabs = [...nav.querySelectorAll('a.mobile-tab')];
    const current = tabs.findIndex(t => t.classList.contains('active'));

    // Animazione d'ingresso coerente con la direzione dello swipe
    try {
        const dir = sessionStorage.getItem('swipe_dir');
        if (dir) {
            sessionStorage.removeItem('swipe_dir');
            const main = document.querySelector('main.container');
            if (main) main.classList.add(dir === 'next' ? 'swipe-in-right' : 'swipe-in-left');
        }
    } catch (e) { /* storage non disponibile */ }

    if (current < 0) return;   // pagine fuori dal menu (notifiche, impostazioni...): niente swipe

    // Lo swipe non deve rubare il gesto a mappe, cursori, caroselli e finestre aperte
    function blocksSwipe(el) {
        for (let n = el; n && n !== document.body; n = n.parentElement) {
            if (n.matches && n.matches('input, textarea, select, .leaflet-container, canvas, [data-no-swipe], dialog[open], .modal, .modal-backdrop, [role="dialog"], [role="slider"]')) return true;
            if (n.scrollWidth > n.clientWidth + 4) {
                const ox = getComputedStyle(n).overflowX;
                if (ox === 'auto' || ox === 'scroll') return true;
            }
        }
        return false;
    }

    let start = null;
    document.addEventListener('touchstart', (e) => {
        start = null;
        if (e.touches.length !== 1 || window.innerWidth > 1200) return;
        const t = e.touches[0];
        // I bordi dello schermo restano ai gesti di sistema (indietro)
        if (t.clientX < 24 || t.clientX > window.innerWidth - 24) return;
        if (blocksSwipe(e.target)) return;
        start = { x: t.clientX, y: t.clientY, time: Date.now() };
    }, { passive: true });

    document.addEventListener('touchend', (e) => {
        if (!start) return;
        const t = e.changedTouches[0];
        const dx = t.clientX - start.x, dy = t.clientY - start.y, dt = Date.now() - start.time;
        start = null;
        if (dt > 600 || Math.abs(dx) < 70 || Math.abs(dx) < Math.abs(dy) * 2.2) return;
        const target = tabs[current + (dx < 0 ? 1 : -1)];
        if (!target) return;
        try { sessionStorage.setItem('swipe_dir', dx < 0 ? 'next' : 'prev'); } catch (err) { /* ignore */ }
        const main = document.querySelector('main.container');
        if (main) main.classList.add(dx < 0 ? 'swipe-out-left' : 'swipe-out-right');
        setTimeout(() => { window.location.href = target.getAttribute('href'); }, 110);
    }, { passive: true });

    document.addEventListener('touchcancel', () => { start = null; }, { passive: true });
    // Tornando indietro con la pagina in cache, togli l'animazione d'uscita
    window.addEventListener('pageshow', () => {
        const main = document.querySelector('main.container');
        if (main) main.classList.remove('swipe-out-left', 'swipe-out-right');
    });
})();
