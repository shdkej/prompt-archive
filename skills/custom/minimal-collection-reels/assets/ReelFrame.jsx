import React from 'react';
import layout from './layout.json';
import grain from './grain.json';

const fixed = (area, extra = {}) => ({
  position: 'absolute',
  left: layout.content.left,
  width: layout.content.width,
  ...area,
  ...extra,
});

function SeriesMark() {
  return <svg aria-hidden="true" viewBox="0 0 50 50" width="43" height="43">
    <path fill="currentColor" d="M25 1C30 15 35 20 49 25C35 30 30 35 25 49C20 35 15 30 1 25C15 20 20 15 25 1Z" />
  </svg>;
}

/** The 9:16 series frame works with an image, an animation or a video as children. */
export function ReelFrame({
  title, subtitle, caption, series, episode, total, children,
  hideCaption = false, fontFamily = 'Pretendard, sans-serif',
}) {
  const {canvas, title: heading, subtitle: sub, media, caption: body, divider, series: footer, colors} = layout;
  const center = {display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center'};
  const lines = {display: 'block', whiteSpace: 'pre-line', wordBreak: 'keep-all'};
  return <div data-frame="series" style={{position: 'absolute', inset: 0, width: canvas.width, height: canvas.height, overflow: 'hidden', fontFamily, color: colors.paper, backgroundColor: colors.background, isolation: 'isolate'}}>
    <div aria-hidden="true" style={{position: 'absolute', inset: 0, background: 'radial-gradient(ellipse at 32% 29%,#2b2b29 0%,#1c1d1c 42%,#111313 73%,#0d0e0e 100%)'}} />
    <div aria-hidden="true" style={{position: 'absolute', inset: 0, opacity: .55, mixBlendMode: 'soft-light', backgroundImage: 'url('+grain+')', backgroundSize: '208px 208px'}} />
    <div style={fixed({top: heading.top, height: heading.height}, center)}>
      <div data-critical="title" style={{...lines, fontSize: heading.size, lineHeight: heading.lineHeight, letterSpacing: -.9, fontWeight: 700}}>{title}</div>
    </div>
    <div style={fixed({top: sub.top}, center)}><div data-critical="subtitle" style={{...lines, fontSize: sub.size, lineHeight: 1.2, fontWeight: 400, color: colors.muted, letterSpacing: -.3}}>{subtitle}</div></div>
    <div data-critical="media" style={fixed({top: media.top, height: media.height}, {border: media.border+'px solid '+colors.rule, boxSizing: 'border-box', background: '#090a0a', overflow: 'hidden'})}>{children}</div>
    <div style={fixed({top: body.top, height: body.height}, center)}>
      {!hideCaption && <div data-critical="caption" style={{...lines, textAlign: 'center', fontSize: body.size, fontWeight: 400, letterSpacing: -.6, lineHeight: body.lineHeight}}>{caption}</div>}
    </div>
    <div data-critical="divider" style={fixed({top: divider.top, height: 1}, {background: 'linear-gradient(90deg,#666762,#444541 60%,#666762)'})}/>
    <div style={fixed({top: footer.top, height: footer.height}, center)}>
      <div data-critical="series" style={{fontSize: footer.size, color: colors.paper, lineHeight: 1.3, fontWeight: 700, letterSpacing: -.35}}>{series} {episode}/{total}</div>
      <span data-critical="star" style={{position: 'absolute', right: 4, top: 2, lineHeight: 0, color: '#c3c4bf'}}><SeriesMark/></span>
    </div>
  </div>;
}
