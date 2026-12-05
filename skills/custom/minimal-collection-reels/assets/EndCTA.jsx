import React from 'react';
import {AbsoluteFill} from 'remotion';
import layout from './layout.json';

/**
 * title and body accept strings with explicit line breaks or React nodes.
 * Pass episode (number or string) to show the plain series footer.
 * series defaults to '미니멀 모으기', total to 100. edit hides all text
 * for a clean editing plate. fontFamily can match an episode's loaded font.
 */
export function EndCTA({
  title,
  body,
  episode,
  series = '미니멀 모으기',
  total = 100,
  edit = false,
  fontFamily = 'Pretendard, sans-serif',
}) {
  const parts = [
    {role: 'headline', text: title, bold: true},
    {role: 'body', text: body, bold: false},
  ];
  if (episode != null) {
    parts.push({role: 'series', text: `${series} ${episode}/${total}`, bold: true});
  }
  return (
    <AbsoluteFill data-cta style={{backgroundColor: layout.colors.background, color: layout.colors.ink, fontFamily}}>
      {episode != null && <div aria-hidden="true" style={{position:'absolute', left:layout.divider.left,
        width:layout.divider.width, top:layout.cta.dividerTop, height:layout.divider.height,
        backgroundColor:layout.colors.rule}}/>}
      {!edit && parts.map(({role, text, bold}) => {
        const {centerY, size, lineHeight} = layout.cta[role];
        return (
          <div key={role} data-role={role} style={{
            position: 'absolute', top: centerY, transform: 'translateY(-50%)',
            left: layout.safe.left, right: layout.canvas.width - layout.safe.right,
            textAlign: 'center', fontWeight: bold ? 700 : 400,
            fontSize: size, lineHeight, whiteSpace: 'pre-line', wordBreak: 'keep-all',
            overflowWrap: 'anywhere', letterSpacing: '-.035em',
          }}>
            {text}
          </div>
        );
      })}
    </AbsoluteFill>
  );
}
