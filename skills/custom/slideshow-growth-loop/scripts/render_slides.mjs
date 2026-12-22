#!/usr/bin/env node
/**
 * Render 9:16 TikTok/Reels slideshow PNGs + optional 3x2 contact sheet via sharp.
 * Supports:
 *   - mode: "kr-4style" (plain / note / reverse / pixel from presets.json)
 *   - mode: "en-tiktok" (bold white fill + thick black outline, upper safe zone)
 *
 * Usage:
 *   node render_slides.mjs --plan plan.json [--fonts-dir /path/to/fonts] [--contact-sheet contact-sheet.png]
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';

const args = process.argv.slice(2);
function getArg(name) {
  const idx = args.indexOf(`--${name}`);
  return idx !== -1 ? args[idx + 1] : null;
}

const planPath = getArg('plan');
const fontsDirArg = getArg('fonts-dir') || process.env.FONTS_DIR || '';
const contactSheetArg = getArg('contact-sheet');

if (!planPath) {
  console.error('Usage: node render_slides.mjs --plan <plan.json> [--fonts-dir <dir>] [--contact-sheet <out.png>]');
  process.exit(2);
}

// Configure FONTCONFIG_FILE before loading sharp so Pango/Cairo sees bundled Korean fonts.
let tempFontConf = null;
if (fontsDirArg && fs.existsSync(fontsDirArg)) {
  const cacheDir = path.join(os.tmpdir(), 'fc-cache-slideshow-growth-loop');
  fs.mkdirSync(cacheDir, { recursive: true });
  tempFontConf = path.join(os.tmpdir(), `fonts-slideshow-${process.pid}.conf`);
  const absFontsDir = path.resolve(fontsDirArg);
  fs.writeFileSync(
    tempFontConf,
    `<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n<fontconfig>\n  <dir>${absFontsDir}</dir>\n  <dir>/usr/share/fonts</dir>\n  <cachedir>${cacheDir}</cachedir>\n</fontconfig>\n`
  );
  process.env.FONTCONFIG_FILE = tempFontConf;
}

function loadSharp() {
  const require = createRequire(import.meta.url);
  const candidates = [];
  if (process.env.SHARP_PATH) candidates.push(process.env.SHARP_PATH);
  candidates.push('sharp');
  // Fallback: look for sharp in sibling workspace repos if globally absent
  const home = os.homedir();
  const wsDir = path.join(home, 'workspace');
  if (fs.existsSync(wsDir)) {
    for (const entry of fs.readdirSync(wsDir)) {
      const pnpmDir = path.join(wsDir, entry, 'node_modules', '.pnpm');
      if (!fs.existsSync(pnpmDir)) continue;
      for (const pkg of fs.readdirSync(pnpmDir)) {
        if (pkg.startsWith('sharp@')) {
          candidates.push(path.join(pnpmDir, pkg, 'node_modules', 'sharp'));
        }
      }
    }
  }
  for (const cand of candidates) {
    try {
      return require(cand);
    } catch {
      // try next candidate
    }
  }
  throw new Error('Could not load sharp. Install sharp or pass SHARP_PATH=/path/to/sharp.');
}

const sharp = loadSharp();

function esc(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

function measureLinePx(str, fontSize, isPixel = false) {
  let w = 0;
  for (const ch of str) {
    if (ch === ' ') w += fontSize * 0.34;
    else if (/[A-Za-z0-9]/.test(ch)) w += fontSize * (isPixel ? 0.64 : 0.56);
    else if (/[.,!?·→\-']/.test(ch)) w += fontSize * 0.38;
    else w += fontSize * (isPixel ? 0.96 : 0.92);
  }
  return Math.ceil(w);
}

function wrapEnLines(text, maxChars = 26) {
  const clean = String(text).replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu, '').trim();
  const out = [];
  for (const rawLine of clean.split('\n')) {
    const line = rawLine.trim();
    if (!line) continue;
    if (line.length <= maxChars) {
      out.push(line);
      continue;
    }
    let cur = '';
    for (const w of line.split(/\s+/)) {
      const cand = cur ? `${cur} ${w}` : w;
      if (cand.length <= maxChars) cur = cand;
      else {
        if (cur) out.push(cur);
        cur = w;
      }
    }
    if (cur) out.push(cur);
  }
  return out;
}

function buildKrBlockSvg(block, centerY, W) {
  const lines = String(block.text).split('\n');
  const style = block.style || 'note';

  if (style === 'note') {
    const fsPx = block.size || 52;
    const lh = Math.round(fsPx * 1.32);
    const padX = 28;
    const padY = 18;
    const maxW = Math.max(...lines.map(l => measureLinePx(l, fsPx)));
    const boxW = Math.min(W - 96, maxW + padX * 2);
    const boxH = lines.length * lh + padY * 2 - Math.round(fsPx * 0.2);
    const boxX = Math.round((W - boxW) / 2);
    const boxY = Math.round(centerY - boxH / 2);
    const textEls = lines.map((l, i) => {
      const ty = boxY + padY + Math.round(fsPx * 0.85) + i * lh;
      return `<text x="${W / 2}" y="${ty}" text-anchor="middle" font-family="Pretendard, Malgun Gothic, sans-serif" font-weight="400" font-size="${fsPx}" fill="#191c20">${esc(l)}</text>`;
    }).join('\n');
    return {
      height: boxH,
      svg: `<rect x="${boxX}" y="${boxY}" width="${boxW}" height="${boxH}" fill="#fffdf7" stroke="#252621" stroke-width="3.5" />\n${textEls}`
    };
  }

  if (style === 'reverse') {
    const fsPx = block.size || 46;
    const lh = Math.round(fsPx * 1.48);
    const padX = 24;
    const padY = 12;
    const totalH = lines.length * lh;
    const topY = Math.round(centerY - totalH / 2);
    const parts = lines.map((l, i) => {
      const lw = measureLinePx(l, fsPx);
      const bw = Math.min(W - 96, lw + padX * 2);
      const bh = fsPx + padY * 2;
      const bx = Math.round((W - bw) / 2);
      const by = topY + i * lh;
      const ty = by + padY + Math.round(fsPx * 0.84);
      return `<rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="#14181b" />\n<text x="${W / 2}" y="${ty}" text-anchor="middle" font-family="Noto Sans KR, Malgun Gothic, sans-serif" font-weight="500" font-size="${fsPx}" fill="#ffffff">${esc(l)}</text>`;
    }).join('\n');
    return { height: totalH + padY, svg: parts };
  }

  if (style === 'pixel') {
    const fsPx = block.size || 36;
    const lh = Math.round(fsPx * 1.4);
    const padX = 18;
    const padY = 10;
    const maxW = Math.max(...lines.map(l => measureLinePx(l, fsPx, true)));
    const boxW = Math.min(W - 96, maxW + padX * 2);
    const boxH = lines.length * lh + padY * 2 - 8;
    const boxX = Math.round((W - boxW) / 2);
    const boxY = Math.round(centerY - boxH / 2);
    const bgRect = block.pill
      ? `<rect x="${boxX}" y="${boxY}" width="${boxW}" height="${boxH}" fill="rgba(255,253,247,0.88)" stroke="#252621" stroke-width="2" />`
      : '';
    const textEls = lines.map((l, i) => {
      const ty = boxY + padY + Math.round(fsPx * 0.86) + i * lh;
      return `<text x="${W / 2}" y="${ty}" text-anchor="middle" font-family="Galmuri11, Malgun Gothic, monospace" font-size="${fsPx}" letter-spacing="-0.8" fill="#191c20">${esc(l)}</text>`;
    }).join('\n');
    return { height: boxH, svg: `${bgRect}\n${textEls}` };
  }

  // plain: Pretendard Light, no background box
  const fsPx = block.size || 48;
  const lh = Math.round(fsPx * 1.38);
  const totalH = lines.length * lh;
  const topY = Math.round(centerY - totalH / 2);
  const dark = block.dark !== false;
  const fg = dark ? '#191c20' : '#ffffff';
  const stroke = dark ? 'none' : 'rgba(20,24,27,0.45)';
  const textEls = lines.map((l, i) => {
    const ty = topY + Math.round(fsPx * 0.85) + i * lh;
    return `<text x="${W / 2}" y="${ty}" text-anchor="middle" font-family="Pretendard Light, Pretendard, Malgun Gothic, sans-serif" font-weight="300" font-size="${fsPx}" fill="${fg}" stroke="${stroke}" stroke-width="${dark ? 0 : 1.5}">${esc(l)}</text>`;
  }).join('\n');
  return { height: totalH, svg: textEls };
}

function buildKrCompositeSvg(blocks, anchorY, W, H) {
  const gap = 22;
  const measured = blocks.map(b => ({ b, h: buildKrBlockSvg(b, 0, W).height }));
  const totalH = measured.reduce((a, m) => a + m.h, 0) + gap * Math.max(0, measured.length - 1);
  let curY = Math.max(Math.round(H * 0.11), Math.round(anchorY - totalH / 2));
  const svgs = [];
  for (const m of measured) {
    const cy = curY + Math.round(m.h / 2);
    svgs.push(buildKrBlockSvg(m.b, cy, W).svg);
    curY += m.h + gap;
  }
  return Buffer.from(`<svg width="${W}" height="${H}" xmlns="http://www.w3.org/2000/svg">${svgs.join('\n')}</svg>`);
}

function buildEnTikTokSvg(text, anchorY, W, H) {
  const fontSize = Math.round(W * 0.056);
  const outlineWidth = Math.round(fontSize * 0.18);
  const lineHeight = Math.round(fontSize * 1.28);
  const lines = wrapEnLines(text, 26);
  const totalH = lines.length * lineHeight;
  let startY = Math.round(anchorY - totalH / 2 + fontSize * 0.85);
  const minY = Math.round(H * 0.11 + fontSize * 0.85);
  const maxY = Math.round(H * 0.78 - totalH + fontSize * 0.85);
  startY = Math.max(minY, Math.min(startY, maxY));

  const els = lines.map((line, i) => {
    const y = startY + i * lineHeight;
    return `
      <text x="${W / 2}" y="${y}" text-anchor="middle"
        font-family="DejaVu Sans, Arial, Helvetica, sans-serif"
        font-weight="700" font-size="${fontSize}"
        fill="none" stroke="#000000" stroke-width="${outlineWidth}"
        stroke-linejoin="round" stroke-linecap="round">${esc(line)}</text>
      <text x="${W / 2}" y="${y}" text-anchor="middle"
        font-family="DejaVu Sans, Arial, Helvetica, sans-serif"
        font-weight="700" font-size="${fontSize}"
        fill="#FFFFFF">${esc(line)}</text>`;
  }).join('\n');
  return Buffer.from(`<svg width="${W}" height="${H}" xmlns="http://www.w3.org/2000/svg">${els}</svg>`);
}

async function buildContactSheet(outPaths, sheetPath) {
  const W = 512;
  const H = 768;
  const GAP = 20;
  const cols = Math.min(3, outPaths.length);
  const rows = Math.ceil(outPaths.length / cols);
  const composites = [];
  for (let i = 0; i < outPaths.length; i++) {
    const col = i % cols;
    const row = Math.floor(i / cols);
    const buf = await sharp(outPaths[i]).resize(W, H).png().toBuffer();
    composites.push({ input: buf, left: GAP + col * (W + GAP), top: GAP + row * (H + GAP) });
  }
  await sharp({
    create: {
      width: W * cols + GAP * (cols + 1),
      height: H * rows + GAP * (rows + 1),
      channels: 4,
      background: { r: 18, g: 18, b: 18, alpha: 1 }
    }
  }).composite(composites).png().toFile(sheetPath);
}

async function main() {
  const planDir = path.dirname(path.resolve(planPath));
  const plan = JSON.parse(fs.readFileSync(planPath, 'utf-8'));
  const W = plan.width || 1024;
  const H = plan.height || 1536;
  const mode = plan.mode || 'kr-4style';
  const rendered = [];

  for (const item of plan.slides || []) {
    const rawPath = path.isAbsolute(item.raw) ? item.raw : path.join(planDir, item.raw);
    const outPath = path.isAbsolute(item.out) ? item.out : path.join(planDir, item.out);
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    const itemMode = item.mode || mode;
    const anchorY = item.anchorY || Math.round(H * (itemMode === 'en-tiktok' ? 0.24 : 0.21));

    const svg = itemMode === 'en-tiktok'
      ? buildEnTikTokSvg(item.text || '', anchorY, W, H)
      : buildKrCompositeSvg(item.blocks || [], anchorY, W, H);

    await sharp(rawPath)
      .resize(W, H, { fit: 'cover', position: 'centre' })
      .composite([{ input: svg, top: 0, left: 0 }])
      .png()
      .toFile(outPath);
    rendered.push(outPath);
    console.log(`✅ ${path.basename(outPath)} (${itemMode}, ${W}x${H})`);
  }

  const sheetTarget = contactSheetArg || plan.contactSheet;
  if (sheetTarget && rendered.length > 0) {
    const absSheet = path.isAbsolute(sheetTarget) ? sheetTarget : path.join(planDir, sheetTarget);
    await buildContactSheet(rendered, absSheet);
    console.log(`🖼️  Contact sheet: ${absSheet}`);
  }
}

try {
  await main();
} finally {
  if (tempFontConf && fs.existsSync(tempFontConf)) {
    fs.unlinkSync(tempFontConf);
  }
}
