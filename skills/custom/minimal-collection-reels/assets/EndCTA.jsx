import React from 'react';
import {AbsoluteFill} from 'remotion';

export function EndCTA({title, body, edit=false}){
  const parts = [
    {role: "headline", text: title, centerY: 809, size: 60, bold: true, color: "#ededed"},
    {role: "body", text: body, centerY: 1064, size: 40, bold: false, color: "#dedede"}
  ];
  return <AbsoluteFill data-cta style={{backgroundColor:'#111111',color:'#eee',fontFamily:'Pretendard,sans-serif'}}>
    {!edit&&parts.map(part=><div key={part.role} data-role={part.role} style={{position:'absolute',top:part.centerY,transform:'translateY(-50%)',left:65,right:65,textAlign:'center',fontWeight:part.bold?700:400,fontSize:part.size,whiteSpace:'pre',lineHeight:part.bold?1.24:1.38,letterSpacing:'-.035em',color:part.color}}>{part.text}</div>)}
  </AbsoluteFill>;
}
