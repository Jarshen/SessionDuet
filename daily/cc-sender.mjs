import {pathToFileURL} from 'node:url';

export async function claudeSender(require) {
  const {query,createSdkMcpServer,tool}=await import(pathToFileURL(require.resolve('@anthropic-ai/claude-agent-sdk')));
  const {z}=require('zod');
  function makeSendServer(send) {
    return createSdkMcpServer({name:'daily_pair',tools:[tool('send',
      '普通信只填 text，最多 2500 字。索证用 evidence（新 UUID，重试沿用），可按上封材料编号追取。委托评审用 review，正式结论用 review_to。登记后勿重复发 ASTRA 信封。',
      {text:z.string(),review:z.boolean().optional(),review_to:z.string().uuid().optional(),
       evidence:z.string().uuid().optional().describe('索证请求的唯一编号'),
       for_review:z.string().uuid().optional().describe('索证所属原评审；当前共享评审自动关联'),
       summary:z.string().optional().describe('写明最终结论、改判、依据和限制，text 放完整共享原文')},async ({text,review,review_to,summary,evidence,for_review},extra)=>{
        try {
          if(typeof extra?.requestId!=='number' && typeof extra?.requestId!=='string')
            throw Error('工具请求缺少编号');
          const id=send(text,extra.requestId,review,review_to,summary,evidence,for_review);
          return {content:[{type:'text',text:'已登记 · '+id}]};
        } catch(error) {
          return {isError:true,content:[{type:'text',text:error.message}]};
        }
      })]});
  }
  return {query,makeSendServer};
}
