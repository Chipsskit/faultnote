// A stand-in for a model server. It speaks the same HTTP format as Gemini, OpenAI and Ollama, so the
// browser tests go through the real client, with its retries and its streaming, and still know the answer.
import { createServer } from 'node:http'

const verdict = (cause, source, quote, summary) => ({
  evidence: [{ source, quote }],
  summary,
  cause,
  next_step: 'Talk to the team that owns this.',
})

function answer(messages) {
  const text = messages.map((message) => message.content).join('\n')
  if (text.includes('checkout-model-down')) return null
  if (text.includes('uncaught:')) {
    const quote = /uncaught: .*/.exec(text)[0]
    return verdict('product_bug', 'console', quote, 'A script on the page stopped with an error.')
  }
  const open = /POST \S+ -> no answer yet.*/.exec(text)
  if (open)
    return verdict('timing', 'network', open[0], 'The order was still being saved when the test gave up.')
  return verdict('product_bug', 'page', 'words that are not on the page', 'An invented reason.')
}

createServer(async (request, response) => {
  let body = ''
  for await (const chunk of request) body += chunk
  if (request.method === 'GET') return response.end('ok')
  const { messages, stream } = JSON.parse(body)

  if (stream) {
    response.writeHead(200, { 'content-type': 'text/event-stream' })
    for (const content of ['Wait for the ', 'response with ', '`page.waitForResponse` ', '[1].']) {
      response.write(`data: ${JSON.stringify({ choices: [{ delta: { content } }] })}\n\n`)
      await new Promise((resolve) => setTimeout(resolve, 60))
    }
    return response.end('data: [DONE]\n\n')
  }

  const reply = answer(messages)
  if (!reply) return response.writeHead(400).end('{"error":"The model is not loaded"}')
  await new Promise((resolve) => setTimeout(resolve, 400)) // long enough to see the live steps
  response.writeHead(200, { 'content-type': 'application/json' })
  response.end(
    JSON.stringify({
      choices: [{ message: { content: JSON.stringify(reply) } }],
      usage: { prompt_tokens: 1200, completion_tokens: 80 },
    }),
  )
}).listen(4010, '127.0.0.1')
