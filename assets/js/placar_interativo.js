let metricaAtual = payload.metricas[0];
let jogadorModalAtual = null;
let oponenteComparacao = "";

const EIXOS_RADAR = [
    { key: "dano", label: "⚔️ Dano" },
    { key: "burst", label: "💥 Burst" },
    { key: "cura", label: "💚 Cura" },
    { key: "suporte", label: "⚡ Suporte" },
    { key: "controle", label: "⏳ Controle" },
    { key: "tanque", label: "🛡️ Tanque" }
];

const fmtInt = (n) => Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const formatarNumero = (n, isMvp) => isMvp ? `${n.toFixed(2).replace(".", ",")} pts` : fmtInt(n);

function extrairDetalhesMagia(m, html = true) {
    const f = (txt, cor) => html ? `<b style="color:${cor};">${txt}</b>` : txt;
    const det = [];
    if (m.dano_tot > 0) det.push(`⚔️ Dano: ${f(fmtInt(m.dano_tot), "#F87171")} (Max: ${fmtInt(m.dano_max)})`);
    if (m.cura_tot > 0) det.push(`💚 Cura: ${f("+" + fmtInt(m.cura_tot), "#34D399")}`);
    if (m.armadura_tot > 0) det.push(`🛡️ Armadura: ${f("+" + fmtInt(m.armadura_tot), "#60A5FA")}`);
    if (m.papm_gain > 0) det.push(`⚡ PA/PM: ${f("+" + m.papm_gain, "#38BDF8")}`);
    if (m.papm_rem > 0) det.push(`⏳ Remov.: ${f("-" + m.papm_rem, "#C084FC")}`);
    if (m.res_rem > 0) det.push(`💥 RES: ${f("-" + m.res_rem, "#FBBF24")}`);
    det.push(`${m.ocorrencias}x`);
    return det.join(" • ");
}

function animarContador(el, alvoFinal, isMvp) {
    const inicial = parseFloat(el.dataset.val || "0");
    el.dataset.val = alvoFinal;
    const inicio = performance.now();
    const passo = (agora) => {
        const p = Math.min((agora - inicio) / 500, 1);
        el.textContent = formatarNumero(inicial + (alvoFinal - inicial) * (1 - Math.pow(1 - p, 3)), isMvp);
        if (p < 1) requestAnimationFrame(passo);
    };
    requestAnimationFrame(passo);
}

function gerarSvgRadarGpi(radarObj, radarVsObj = null) {
    const cx = 160, cy = 118, R = 80;
    const teias = [1.0, 0.75, 0.5, 0.25].map((fator, idx) => {
        const pts = EIXOS_RADAR.map((_, i) => {
            const ang = (-Math.PI / 2) + (i * Math.PI / 3);
            return `${(cx + R * fator * Math.cos(ang)).toFixed(1)},${(cy + R * fator * Math.sin(ang)).toFixed(1)}`;
        }).join(" ");
        return `<polygon points="${pts}" fill="${idx % 2 === 0 ? "#1F2636" : "#181E2C"}" stroke="#2E374D" stroke-width="1" />`;
    }).join("");

    let eixosHtml = "", labelsHtml = "";
    const calcPts = (obj) => EIXOS_RADAR.map((eixo, i) => {
        const ang = (-Math.PI / 2) + (i * Math.PI / 3);
        const rVal = R * (Math.max(8, Math.min(100, obj[eixo.key] || 0)) / 100);
        return { x: cx + rVal * Math.cos(ang), y: cy + rVal * Math.sin(ang) };
    });

    EIXOS_RADAR.forEach((eixo, i) => {
        const ang = (-Math.PI / 2) + (i * Math.PI / 3);
        eixosHtml += `<line x1="${cx}" y1="${cy}" x2="${(cx + R * Math.cos(ang)).toFixed(1)}" y2="${(cy + R * Math.sin(ang)).toFixed(1)}" stroke="#2E374D" stroke-width="1" />`;
        labelsHtml += `<text x="${(cx + (R + 26) * Math.cos(ang)).toFixed(1)}" y="${(cy + (R + 18) * Math.sin(ang)).toFixed(1)}" fill="#CBD3E6" font-size="11" font-weight="700" text-anchor="middle" dominant-baseline="middle">${eixo.label}</text>`;
    });

    const ptsMain = calcPts(radarObj);
    const polyMain = ptsMain.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    const dotsMain = ptsMain.map(p => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="3.5" fill="#F0E6D2" stroke="#C8AA6E" stroke-width="1.5" />`).join("");

    let vsLayer = "";
    if (radarVsObj) {
        const ptsVs = calcPts(radarVsObj);
        const polyVs = ptsVs.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
        const dotsVs = ptsVs.map(p => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="3" fill="#E84057" stroke="#FFF" stroke-width="1" />`).join("");
        vsLayer = `<polygon points="${polyVs}" fill="rgba(232,64,87,0.20)" stroke="#E84057" stroke-width="2" stroke-dasharray="4 2" />${dotsVs}`;
    }

    return `<svg viewBox="0 0 320 236" width="100%" style="max-width:295px;display:block;">${teias}${eixosHtml}${vsLayer}<polygon points="${polyMain}" fill="rgba(200,170,110,0.24)" stroke="#C8AA6E" stroke-width="2.2" />${dotsMain}${labelsHtml}</svg>`;
}

function gerarUrlPerfil(nome) {
    const params = new URLSearchParams();
    params.set("player", nome);
    if (payload.servidor) {
        params.set("server", payload.servidor);
    }
    let basePath = "/";
    try {
        basePath = window.top.location.pathname || "/";
    } catch (e) {
        if (document.referrer) {
            try {
                basePath = new URL(document.referrer).pathname || "/";
            } catch (_) {}
        }
    }
    return `${basePath}?${params.toString()}`;
}

function visitarPerfilJogador(nome) {
    if (!nome) return;
    const targetUrl = gerarUrlPerfil(nome);
    try {
        window.top.location.href = targetUrl;
    } catch (e) {
        window.open(targetUrl, "_top");
    }
}

function alterarComparacaoModal(nomeOp) {
    oponenteComparacao = nomeOp;
    if (jogadorModalAtual) abrirModalJogador(jogadorModalAtual, true);
}

function abrirModalJogador(j, manterComparacao = false) {
    jogadorModalAtual = j;
    if (!manterComparacao) oponenteComparacao = "";

    const isMvp = j.nome.trim() === payload.mvp;
    const isSvp = j.nome.trim() === payload.svp;
    const status = isMvp ? "👑 MVP DA PARTIDA" : (isSvp ? "🛡️ SVP DA DERROTA" : `TIME ${j.time.toUpperCase()}`);

    const outrosJogadores = payload.jogadores.filter(op => op.nome !== j.nome);
    const opcoesVs = outrosJogadores.map(op =>
        `<option value="${op.nome}" ${oponenteComparacao === op.nome ? "selected" : ""}>${op.nome} (${op.classe})</option>`
    ).join("");

    document.getElementById("modal-header-info").innerHTML = `
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <span style="font-size:15px;font-weight:800;color:#F0E6D2;">Perfil GPI</span>
            <span style="font-size:11px;font-weight:700;padding:2px 8px;border-radius:4px;background:rgba(200,170,110,0.16);color:#C8AA6E;border:1px solid rgba(200,170,110,0.4);">
                ${status} • ${j.score_mvp.toFixed(2).replace(".", ",")} pts
            </span>
            ${outrosJogadores.length ? `
                <label class="vs-select-wrap">
                    <span>⚔️ VS:</span>
                    <select onchange="alterarComparacaoModal(this.value)">
                        <option value="">Nenhum</option>
                        ${opcoesVs}
                    </select>
                </label>` : ""}
        </div>`;

    const badgesHtml = j.badges?.length
        ? j.badges.map(b => `<span class="moba-badge-pill" style="color:${b.cor};background:${b.cor}1F;" title="${b.descricao || ""}">${b.icone} ${b.titulo}</span>`).join("")
        : `<span style="font-size:11px;color:#7E889E;">Sem badges especiais nesta partida</span>`;

    const dicas = (payload.insights && payload.insights[j.nome]) || [];
    const insightsHtml = dicas.length
        ? `<div class="moba-insights-box">${dicas.map(d =>
            `<div class="moba-insight-row"><span>${d.tipo === "warn" ? "⚠️" : d.tipo === "pos" ? "✅" : "📊"}</span><span>${d.texto}</span></div>`
        ).join("")}</div>`
        : "";

    const magias = payload.magias[j.nome] || [];
    const maxPct = Math.max(...magias.map(m => m.pct_mvp || 0), 1);
    const magiasHtml = !magias.length
        ? `<div style="text-align:center;color:#8E98B0;padding:20px;font-size:12px;">Nenhuma magia registrada para este jogador.</div>`
        : magias.map((m, idx) => {
            const larg = m.pct_mvp > 0 ? Math.max((m.pct_mvp / maxPct) * 100, 4) : 0;
            const icoSpellHtml = m.icone
                ? `<img src="${m.icone}" alt="" class="moba-spell-icon" onerror="this.style.display='none'">`
                : "";
            return `
                <div class="moba-spell-item">
                    <div class="moba-spell-top">
                        <div style="display:flex;align-items:center;gap:7px;min-width:0;">
                            <span class="moba-spell-rank">#${idx + 1}</span>
                            ${icoSpellHtml}
                            <span class="moba-spell-name">${m.nome}</span>
                        </div>
                        <span class="moba-spell-impact">${m.pct_mvp.toFixed(1).replace(".", ",")}% do impacto</span>
                    </div>
                    <div class="moba-progress-bg"><div class="moba-progress-fill" style="width:${larg.toFixed(1)}%;"></div></div>
                    <div class="moba-spell-metrics">${extrairDetalhesMagia(m, true)}</div>
                </div>`;
        }).join("");

    const radar = payload.radar[j.nome] || { bruto: {} };
    const radarVs = oponenteComparacao ? (payload.radar[oponenteComparacao] || null) : null;
    const b = radar.bruto || {};

    const legendaVsHtml = radarVs
        ? `<div class="moba-vs-legend"><span style="color:#C8AA6E;">● ${j.nome}</span><span style="color:#E84057;">● ${oponenteComparacao}</span></div>`
        : "";

    document.getElementById("modal-profile-body").innerHTML = `
        <div class="moba-grid">
            <div class="moba-col-left">
                <div class="moba-identity-row">
                    <div class="moba-avatar-ring">${j.icone ? `<img src="${j.icone}">` : `<div>${j.emoji}</div>`}</div>
                    <div style="min-width:0;text-align:left;">
                        <div class="moba-player-title moba-player-link" role="button" tabindex="0" title="Visitar perfil de ${j.nome}" onclick="visitarPerfilJogador(${JSON.stringify(j.nome).replace(/"/g, '&quot;')})">${j.nome} <span class="moba-player-link-icon">↗</span></div>
                        <div style="font-size:12px;color:#9AA3B8;">${j.classe} • Time ${j.time}</div>
                        <div class="moba-role-badge">🎯 Função: ${j.papel}</div>
                    </div>
                </div>
                <div class="moba-radar-wrap">
                    ${legendaVsHtml}
                    ${gerarSvgRadarGpi(radar, radarVs)}
                    <div class="moba-badges-wrap">${badgesHtml}</div>
                </div>
                ${insightsHtml}
                <div class="moba-gpi-stats-grid">
                    <div class="moba-gpi-stat"><span>⚔️ Dano Total</span><span>${fmtInt(b.dano || 0)}</span></div>
                    <div class="moba-gpi-stat"><span>⏱️ DPT Vivo</span><span>${fmtInt(b.dpt || 0)}/t</span></div>
                    <div class="moba-gpi-stat"><span>🎯 Part. K.O.</span><span>${b.kp || 0}% KP</span></div>
                    <div class="moba-gpi-stat"><span>💥 Maior Hit</span><span>${fmtInt(b.burst || 0)}</span></div>
                    <div class="moba-gpi-stat"><span>💚 Cura Feita</span><span>${fmtInt(b.cura || 0)}</span></div>
                    <div class="moba-gpi-stat"><span>🛡️ Armadura</span><span>+${fmtInt(b.armadura || 0)}</span></div>
                </div>
            </div>
            <div class="moba-col-right">
                <div class="moba-section-title"><span>🔥 Magias • Contribuição no Desempenho</span><span style="font-size:10px;color:#7E889E;">Soma = 100% das ações</span></div>
                <div class="moba-spells-scroll">${magiasHtml}</div>
            </div>
        </div>`;
    document.getElementById("spell-modal").classList.add("open");
}

async function baixarPerfilPng() {
    if (!jogadorModalAtual) return;
    const btn = document.getElementById("btn-baixar-gpi");
    const txtOrig = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = "⏳ Gerando...";

    try {
        const j = jogadorModalAtual;
        const radar = payload.radar[j.nome] || { bruto: {} };
        const radarVs = oponenteComparacao ? (payload.radar[oponenteComparacao] || null) : null;
        const b = radar.bruto || {};
        const magias = payload.magias[j.nome] || [];
        const dicas = (payload.insights && payload.insights[j.nome]) || [];

        const W = 1060;
        const alturaColEsq = 615 + (dicas.length > 0 ? 78 : 0) + (radarVs ? 22 : 0);
        const alturaColDir = 110 + Math.max(magias.length, 1) * 75;
        const H = Math.max(alturaColEsq, alturaColDir) + 85;

        const canvas = document.createElement("canvas");
        canvas.width = W * 2;
        canvas.height = H * 2;
        const ctx = canvas.getContext("2d");
        ctx.scale(2, 2);

        const rect = (x, y, w, h, r, fill, stroke) => {
            ctx.beginPath();
            ctx.roundRect(x, y, w, h, r);
            if (fill) { ctx.fillStyle = fill; ctx.fill(); }
            if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1; ctx.stroke(); }
        };
        const txt = (str, x, y, font, cor, align = "left") => {
            ctx.font = font; ctx.fillStyle = cor; ctx.textAlign = align; ctx.fillText(str, x, y);
        };
        const wrapText = (str, x, y, maxW, lineH) => {
            const words = str.split(" ");
            let line = "", curY = y;
            for (const w of words) {
                const test = line ? `${line} ${w}` : w;
                if (ctx.measureText(test).width > maxW && line) {
                    ctx.fillText(line, x, curY);
                    line = w;
                    curY += lineH;
                } else {
                    line = test;
                }
            }
            if (line) ctx.fillText(line, x, curY);
            return curY + lineH;
        };
        const carregarImg = (src) => new Promise(res => {
            if (!src) return res(null);
            const img = new Image();
            if (!src.startsWith("data:")) img.crossOrigin = "anonymous";
            img.onload = () => res(img);
            img.onerror = () => res(null);
            img.src = src;
        });

        // Fundo e Cabeçalho
        rect(0, 0, W, H, 14, "#0F141F", "#2D364B");
        rect(0, 0, W, 56, [14, 14, 0, 0], "#181F2F", "#2A3347");
        const tituloTopo = radarVs ? `Perfil GPI • ${j.nome} vs ${oponenteComparacao}` : "Perfil GPI • Relatório de Combate Wakfu";
        txt(tituloTopo, 24, 34, "800 17px system-ui, sans-serif", "#F0E6D2");

        const isMvp = j.nome.trim() === payload.mvp, isSvp = j.nome.trim() === payload.svp;
        const badgeHdr = `${isMvp ? "👑 MVP DA PARTIDA" : isSvp ? "🛡️ SVP DA DERROTA" : `TIME ${j.time.toUpperCase()}`} • ${j.score_mvp.toFixed(2).replace(".", ",")} pts`;
        ctx.font = "700 12px system-ui, sans-serif";
        const bw = ctx.measureText(badgeHdr).width + 20;
        rect(W - bw - 24, 16, bw, 25, 5, "rgba(200,170,110,0.16)", "rgba(200,170,110,0.45)");
        txt(badgeHdr, W - bw - 14, 33, "700 12px system-ui, sans-serif", "#C8AA6E");

        // Colunas Esquerda e Direita
        const pad = 20, gap = 18, colW = (W - pad * 2 - gap) / 2, colY = 74, colH = H - colY - pad;
        rect(pad, colY, colW, colH, 12, "#161C2A", "#283145");
        rect(pad + colW + gap, colY, colW, colH, 12, "#161C2A", "#283145");

        // Avatar + Identidade
        const avX = pad + 48, avY = colY + 48, avR = 28;
        ctx.beginPath(); ctx.arc(avX, avY, avR + 2.5, 0, Math.PI * 2); ctx.fillStyle = "#C8AA6E"; ctx.fill();
        const imgAvatar = await carregarImg(j.icone);
        if (imgAvatar) {
            ctx.save(); ctx.beginPath(); ctx.arc(avX, avY, avR, 0, Math.PI * 2); ctx.clip();
            ctx.drawImage(imgAvatar, avX - avR, avY - avR, avR * 2, avR * 2);
            ctx.restore();
        } else {
            ctx.beginPath(); ctx.arc(avX, avY, avR, 0, Math.PI * 2); ctx.fillStyle = "#0D111A"; ctx.fill();
            txt(j.emoji || "⚔️", avX, avY + 8, "24px system-ui", "#FFF", "center");
        }

        txt(j.nome, pad + 90, colY + 38, "800 19px system-ui, sans-serif", "#F0E6D2");
        txt(`${j.classe} • Time ${j.time}`, pad + 90, colY + 56, "500 12px system-ui, sans-serif", "#9AA3B8");
        const roleTxt = `🎯 FUNÇÃO: ${j.papel.toUpperCase()}`;
        ctx.font = "700 10.5px system-ui, sans-serif";
        rect(pad + 90, colY + 64, ctx.measureText(roleTxt).width + 18, 21, 5, "rgba(200,170,110,0.14)", "rgba(200,170,110,0.45)");
        txt(roleTxt, pad + 99, colY + 78, "700 10.5px system-ui, sans-serif", "#E6C88B");

        // Legenda VS (se ativo)
        const cx = pad + colW / 2;
        let cy = colY + 230;
        if (radarVs) {
            cy += 16;
            txt(`● ${j.nome}`, cx - 10, colY + 112, "700 11px system-ui, sans-serif", "#C8AA6E", "right");
            txt(`● ${oponenteComparacao}`, cx + 10, colY + 112, "700 11px system-ui, sans-serif", "#E84057", "left");
        }

        // Radar GPI
        const R = 82;
        [1.0, 0.75, 0.5, 0.25].forEach((fator, idx) => {
            ctx.beginPath();
            EIXOS_RADAR.forEach((_, i) => {
                const ang = (-Math.PI / 2) + (i * Math.PI / 3);
                const x = cx + R * fator * Math.cos(ang), y = cy + R * fator * Math.sin(ang);
                i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
            });
            ctx.closePath(); ctx.fillStyle = idx % 2 === 0 ? "#1F2636" : "#181E2C"; ctx.fill();
            ctx.strokeStyle = "#2E374D"; ctx.lineWidth = 1; ctx.stroke();
        });

        const getPts = (obj) => EIXOS_RADAR.map((eixo, i) => {
            const ang = (-Math.PI / 2) + (i * Math.PI / 3);
            const rVal = R * (Math.max(8, Math.min(100, obj[eixo.key] || 0)) / 100);
            return { x: cx + rVal * Math.cos(ang), y: cy + rVal * Math.sin(ang) };
        });

        EIXOS_RADAR.forEach((eixo, i) => {
            const ang = (-Math.PI / 2) + (i * Math.PI / 3);
            ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + R * Math.cos(ang), cy + R * Math.sin(ang)); ctx.strokeStyle = "#2E374D"; ctx.stroke();
            txt(eixo.label, cx + (R + 28) * Math.cos(ang), cy + (R + 18) * Math.sin(ang) + 4, "700 11px system-ui, sans-serif", "#CBD3E6", "center");
        });

        if (radarVs) {
            const ptsVs = getPts(radarVs);
            ctx.beginPath();
            ptsVs.forEach((pt, i) => i === 0 ? ctx.moveTo(pt.x, pt.y) : ctx.lineTo(pt.x, pt.y));
            ctx.closePath(); ctx.fillStyle = "rgba(232,64,87,0.20)"; ctx.fill(); ctx.strokeStyle = "#E84057"; ctx.lineWidth = 2; ctx.stroke();
        }

        const ptsRadar = getPts(radar);
        ctx.beginPath();
        ptsRadar.forEach((pt, i) => i === 0 ? ctx.moveTo(pt.x, pt.y) : ctx.lineTo(pt.x, pt.y));
        ctx.closePath(); ctx.fillStyle = "rgba(200,170,110,0.25)"; ctx.fill(); ctx.strokeStyle = "#C8AA6E"; ctx.lineWidth = 2.2; ctx.stroke();
        ptsRadar.forEach(pt => { ctx.beginPath(); ctx.arc(pt.x, pt.y, 3.5, 0, Math.PI * 2); ctx.fillStyle = "#F0E6D2"; ctx.fill(); ctx.strokeStyle = "#C8AA6E"; ctx.lineWidth = 1.5; ctx.stroke(); });

        // Badges com quebra automática de linha
        let curY = cy + R + 34;
        if (j.badges?.length) {
            ctx.font = "700 10.5px system-ui, sans-serif";
            const maxRowW = colW - 32;
            const linhasBadges = [[]];
            let wLinha = 0;

            j.badges.forEach(bg => {
                const label = `${bg.icone} ${bg.titulo}`;
                const itemW = ctx.measureText(label).width + 18;
                if (wLinha + itemW > maxRowW && linhasBadges[linhasBadges.length - 1].length > 0) {
                    linhasBadges.push([]);
                    wLinha = 0;
                }
                linhasBadges[linhasBadges.length - 1].push({ txt: label, cor: bg.cor || "#C8AA6E", w: itemW });
                wLinha += itemW + 6;
            });

            linhasBadges.forEach(linha => {
                const totW = linha.reduce((acc, it) => acc + it.w, 0) + (linha.length - 1) * 6;
                let bx = cx - totW / 2;
                linha.forEach(it => {
                    rect(bx, curY, it.w, 22, 6, "#101520", it.cor);
                    txt(it.txt, bx + 9, curY + 15, "700 10.5px system-ui, sans-serif", it.cor);
                    bx += it.w + 6;
                });
                curY += 28;
            });
        }

        // Caixa de Coach Insights (Feedbacks)
        if (dicas.length) {
            curY += 4;
            const boxX = pad + 18, boxW = colW - 36;
            const boxH = dicas.length * 32 + 12;
            rect(boxX, curY, boxW, boxH, 8, "#101520", "#242D40");
            let iy = curY + 17;
            ctx.font = "500 10.5px system-ui, sans-serif";
            dicas.forEach(d => {
                const ico = d.tipo === "warn" ? "⚠️" : d.tipo === "pos" ? "✅" : "📊";
                const textoLimpo = `${ico} ${d.texto.replace(/<[^>]*>/g, "")}`;
                ctx.fillStyle = "#CBD3E6";
                wrapText(textoLimpo, boxX + 10, iy, boxW - 20, 13);
                iy += 31;
            });
            curY += boxH + 10;
        } else {
            curY += 8;
        }

        // Grid 3x2 de Estatísticas
        const cardW = (colW - 52) / 3;
        [
            { l: "⚔️ DANO", v: fmtInt(b.dano || 0) },
            { l: "⏱️ DPT VIVO", v: `${fmtInt(b.dpt || 0)}/t` },
            { l: "🎯 PART. K.O.", v: `${b.kp || 0}% KP` },
            { l: "💥 MAIOR HIT", v: fmtInt(b.burst || 0) },
            { l: "💚 CURA", v: fmtInt(b.cura || 0) },
            { l: "🛡️ ARMADURA", v: `+${fmtInt(b.armadura || 0)}` }
        ].forEach((st, i) => {
            const sx = pad + 18 + (i % 3) * (cardW + 8), sy = curY + Math.floor(i / 3) * 54;
            rect(sx, sy, cardW, 47, 8, "#101520", "#242D40");
            txt(st.l, sx + 10, sy + 17, "700 9.5px system-ui, sans-serif", "#8E98B0");
            txt(st.v, sx + 10, sy + 36, "800 13.5px system-ui, sans-serif", "#F0F3FA");
        });

        // Coluna Direita: Magias por importância
        const rx = pad + colW + gap + 18, rInnerW = colW - 36;
        txt("🔥 MAGIAS • CONTRIBUIÇÃO NO DESEMPENHO", rx, colY + 28, "800 12px system-ui, sans-serif", "#CBD3E6");
        const maxPct = Math.max(...magias.map(m => m.pct_mvp || 0), 1);
        const imgsMagias = await Promise.all(magias.map(m => carregarImg(m.icone)));

        magias.forEach((m, idx) => {
            const my = colY + 46 + idx * 75;
            const imgMagia = imgsMagias[idx];
            rect(rx, my, rInnerW, 66, 9, "#101520", "#242D40");
            rect(rx + 10, my + 10, 28, 19, 5, "rgba(200,170,110,0.14)", "rgba(200,170,110,0.35)");
            txt(`#${idx + 1}`, rx + 16, my + 23, "800 11px system-ui, sans-serif", "#C8AA6E");

            let nomeX = rx + 46;
            if (imgMagia) {
                const ix = rx + 44, iy = my + 9.5, isize = 20;
                ctx.save();
                ctx.beginPath();
                ctx.roundRect(ix, iy, isize, isize, 4);
                ctx.clip();
                ctx.drawImage(imgMagia, ix, iy, isize, isize);
                ctx.restore();
                rect(ix, iy, isize, isize, 4, null, "rgba(200,170,110,0.45)");
                nomeX = rx + 70;
            }

            txt(m.nome, nomeX, my + 24, "700 13px system-ui, sans-serif", "#F0F3FA");
            txt(`${m.pct_mvp.toFixed(1).replace(".", ",")}% do impacto`, rx + rInnerW - 12, my + 24, "800 11.5px system-ui, sans-serif", "#E6C88B", "right");

            rect(rx + 10, my + 34, rInnerW - 22, 5, 3, "#1E2536", null);
            const relPct = m.pct_mvp > 0 ? Math.max((m.pct_mvp / maxPct) * 100, 4) : 0;
            if (relPct > 0) rect(rx + 10, my + 34, ((rInnerW - 22) * relPct) / 100, 5, 3, "#C8AA6E", null);
            txt(extrairDetalhesMagia(m, false), rx + 10, my + 55, "500 11px system-ui, sans-serif", "#9AA3B8");
        });

        const link = document.createElement("a");
        link.download = `perfil_gpi_${j.nome.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9_-]+/g, "_")}.png`;
        link.href = canvas.toDataURL("image/png");
        document.body.appendChild(link); link.click(); document.body.removeChild(link);
    } catch (err) {
        alert("Erro ao gerar PNG: " + (err?.message || err));
    } finally {
        btn.disabled = false; btn.innerHTML = txtOrig;
    }
}

const fecharModal = () => document.getElementById("spell-modal").classList.remove("open");
const fecharModalFora = (e) => { if (e.target.id === "spell-modal") fecharModal(); };
document.addEventListener("keydown", (e) => { if (e.key === "Escape") fecharModal(); });

function construirEstrutura() {
    const tabsEl = document.getElementById("tabs-container");
    payload.metricas.forEach((m, idx) => {
        const btn = document.createElement("button");
        btn.className = "tab-btn" + (idx === 0 ? " active" : "");
        btn.textContent = m;
        btn.onclick = () => {
            metricaAtual = m;
            document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
            btn.classList.add("active");
            atualizarValores(m);
        };
        tabsEl.appendChild(btn);
    });

    const stageEl = document.getElementById("stage");
    stageEl.style.height = `${payload.jogadores.length * ROW_HEIGHT}px`;

    payload.jogadores.forEach((j, idx) => {
        const isAzul = j.time === "Azul", corBorda = isAzul ? "#0AC8B9" : "#E84057";
        const avatar = j.icone ? `<img src="${j.icone}" class="avatar" style="border:2px solid ${corBorda};">` : `<div class="avatar-fallback" style="border:2px solid ${corBorda};">${j.emoji}</div>`;
        const badges = j.badges?.length
            ? `<div class="badges-strip">${j.badges.slice(0, 3).map(b => `<span class="opgg-pill" style="color:${b.cor};" title="${b.descricao || ""}">${b.icone} ${b.titulo}</span>`).join("")}</div>`
            : "";

        const row = document.createElement("div");
        row.className = "row"; row.id = `row-${idx}`; row.style.height = `${ROW_HEIGHT}px`; row.style.transform = `translateY(${idx * ROW_HEIGHT}px)`;
        row.innerHTML = `
            <div id="rank-${idx}" class="rank-badge"></div>
            <div class="player-info" id="pinfo-${idx}" title="Clique para abrir o perfil GPI de ${j.nome}">
                <div class="player-text"><div class="player-name" title="${j.nome}">${j.nome}</div><div class="player-class">${j.classe}</div>${badges}</div>
                ${avatar}
            </div>
            <div class="bar-track">
                <div id="fill-${idx}" class="bar-fill ${isAzul ? "bar-azul" : "bar-vermelho"}"></div>
                <span id="val-${idx}" class="bar-value" data-val="0">0,00 pts</span>
                <span id="sub-${idx}" class="bar-subvalue"></span>
            </div>`;
        stageEl.appendChild(row);
        document.getElementById(`pinfo-${idx}`).onclick = () => abrirModalJogador(j);
    });
    setTimeout(() => atualizarValores(metricaAtual), 60);
}

function atualizarValores(metrica) {
    const isMvp = metrica === "Ranking MVP";
    const titulos = {
        "Ranking MVP": "Ranking MVP (MVP da Vitória 👑 vs. SVP da Derrota 🛡️)",
        "Dano": "Dano Causado (DPT Vivo vs. Dano Sofrido)",
        "Curas": "Curas Realizadas (vs. Curas Recebidas)",
        "Armadura": "Armadura Gerada (vs. Recebida e Absorvida)",
        "PA/PM Ganho": "PA/PM Ganho (Próprio e Concedido a Aliados)",
        "PA/PM Removido": "PA/PM Removido (vs. PA/PM Perdido)"
    };
    document.getElementById("titulo-metrica").textContent = titulos[metrica] || metrica;

    const mapa = payload.dados[metrica] || {};
    const maxVal = Math.max(...Object.values(mapa).map(o => o.val || 0), 0.01);

    payload.jogadores
        .map((j, idx) => ({ idx, nome: j.nome.trim(), val: mapa[j.nome]?.val || 0 }))
        .sort((a, b) => isMvp
            ? ((a.nome === payload.mvp ? 0 : a.nome === payload.svp ? 1 : 2) - (b.nome === payload.mvp ? 0 : b.nome === payload.svp ? 1 : 2)) || (b.val - a.val)
            : b.val - a.val
        )
        .forEach((item, pos) => {
            document.getElementById(`row-${item.idx}`).style.transform = `translateY(${pos * ROW_HEIGHT}px)`;
            const rankEl = document.getElementById(`rank-${item.idx}`);
            if (isMvp && item.nome === payload.mvp) { rankEl.textContent = "👑"; rankEl.className = "rank-badge rank-1"; }
            else if (isMvp && item.nome === payload.svp) { rankEl.textContent = "🛡️"; rankEl.className = "rank-badge rank-svp"; }
            else { rankEl.textContent = `#${pos + 1}`; rankEl.className = !isMvp && pos === 0 && item.val > 0 ? "rank-badge rank-1" : "rank-badge"; }
        });

    payload.jogadores.forEach((j, idx) => {
        const info = mapa[j.nome] || { val: 0, sub: "" };
        document.getElementById(`fill-${idx}`).style.width = `${info.val > 0 ? Math.max((info.val / maxVal) * 76, 1.5) : 0}%`;
        animarContador(document.getElementById(`val-${idx}`), info.val, isMvp);
        document.getElementById(`sub-${idx}`).textContent = info.sub || "";
    });
}

construirEstrutura();