import React from 'react';
import layout from './layout.json';

const block=(area,more={})=>({position:'absolute',...layout.content,...area,...more});
const center={display:'flex',alignItems:'center',justifyContent:'center',textAlign:'center'};
const lines={display:'block',whiteSpace:'pre-line',wordBreak:'keep-all'};

/** Overlay centered text on a full-width panel or a full-bleed photo/video. */
export function ReelFrame({title,caption,aside,asideColor,underlinePhrase,series,episode,total,children,fullBleed=false,hideCaption=false,captionVisible=true,fontFamily='Pretendard, sans-serif'}) {
  const {canvas,title:heading,media,caption:body,divider,series:footer,colors}=layout;
  let captionContent=caption;
  if (typeof caption === 'string' && underlinePhrase) {
    const start=caption.indexOf(underlinePhrase);
    if (start >= 0) {
      captionContent=<>{caption.slice(0,start)}<span style={{textDecorationLine:'underline',textDecorationStyle:'solid',textDecorationThickness:'0.065em',textUnderlineOffset:'0.14em'}}>{underlinePhrase}</span>{caption.slice(start+underlinePhrase.length)}</>;
    }
  }
  if(fullBleed){
    return <div data-frame="full-bleed" style={{position:'absolute',inset:0,...canvas,overflow:'hidden',fontFamily,color:colors.onPhoto,background:colors.ink}}>
      <div data-media="full-bleed" style={{position:'absolute',inset:0}}>{children}</div>
      {captionVisible&&caption&&<div style={block({top:layout.fullBleed.captionTop,height:layout.fullBleed.captionHeight},center)}>
        <div style={{position:'relative',maxWidth:'100%'}}>
          <div data-caption-shade="" aria-hidden="true" style={{position:'absolute',inset:'-5px -19px',background:'rgba(14,14,13,.77)',filter:'blur(6px)'}}/>
          <span data-critical={hideCaption?undefined:'caption'} style={{...lines,position:'relative',visibility:hideCaption?'hidden':'visible',fontSize:layout.fullBleed.captionSize,fontWeight:400,letterSpacing:-.6,lineHeight:layout.fullBleed.captionLineHeight,textShadow:'0 1px 3px #1119'}}>{captionContent}</span>
        </div>
      </div>}
    </div>;
  }
  return <div data-frame="series" style={{position:'absolute',inset:0,...canvas,overflow:'hidden',fontFamily,color:colors.ink,background:colors.background}}>
    <div data-media="wide" style={{position:'absolute',...media,background:colors.background,overflow:'hidden'}}>{children}</div>
    <div style={block({top:heading.top,height:heading.height,left:heading.left,width:heading.width},center)}>
      <div data-critical="title" style={{...lines,fontSize:heading.size,lineHeight:heading.lineHeight,letterSpacing:-.9,fontWeight:700}}>{title}</div>
    </div>
    {aside && captionVisible && !hideCaption && <div data-aside="" style={block({top:media.top+media.height+44},{transform:'translateY(-50%)',textAlign:'center',color:asideColor??colors.muted,fontSize:31,fontWeight:400,lineHeight:1.26})}>{aside}</div>}
    <div style={block({top:body.top,height:body.height},center)}>
      {!hideCaption&&<div data-critical="caption" style={{...lines,fontSize:body.size,fontWeight:400,letterSpacing:-.6,lineHeight:body.lineHeight}}>{captionContent}</div>}
    </div>
    <div data-critical="divider" style={block({...divider,height:1},{background:colors.rule})}/>
    <div style={block({top:footer.top,height:footer.height},center)}>
      <div data-critical="series" style={{fontSize:footer.size,lineHeight:1.3,fontWeight:700,letterSpacing:-.35}}>{series} {episode}/{total}</div>
    </div>
  </div>;
}
