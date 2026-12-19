/**
 * Cloudflare Worker - WhatsApp Webhook Receiver for Padmayra
 * 
 * Deploys to Cloudflare Workers (FREE: 100,000 requests/day)
 * Receives WhatsApp webhook → saves photo to R2 → triggers GitHub Actions
 * 
 * Setup:
 * 1. Go to Cloudflare Dashboard → Workers & Pages
 * 2. Create Worker → paste this code
 * 3. Add R2 bucket binding named "PADMAYRA_BUCKET"
 * 4. Add secrets: GITHUB_TOKEN, GITHUB_REPO, WHATSAPP_VERIFY_TOKEN, WHATSAPP_ACCESS_TOKEN
 * 5. Set WhatsApp webhook URL to: https://padmayra-webhook.YOUR_SUBDOMAIN.workers.dev/webhook/whatsapp
 */

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    
    // CORS headers
    const corsHeaders = {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, X-Hub-Signature-256',
    };

    if (request.method === 'OPTIONS') {
      return new Response(null, { headers: corsHeaders });
    }

    // Health check
    if (url.pathname === '/health') {
      return new Response(JSON.stringify({ status: 'ok', service: 'padmayra-webhook' }), {
        headers: { ...corsHeaders, 'Content-Type': 'application/json' }
      });
    }

    // WhatsApp webhook verification (GET)
    if (url.pathname === '/webhook/whatsapp' && request.method === 'GET') {
      return handleVerification(request, env, corsHeaders);
    }

    // WhatsApp webhook receiver (POST)
    if (url.pathname === '/webhook/whatsapp' && request.method === 'POST') {
      return handleWebhook(request, env, ctx, corsHeaders);
    }

    return new Response('Not Found', { status: 404, headers: corsHeaders });
  }
};

async function handleVerification(request, env, corsHeaders) {
  const url = new URL(request.url);
  const mode = url.searchParams.get('hub.mode');
  const challenge = url.searchParams.get('hub.challenge');
  const verifyToken = url.searchParams.get('hub.verify_token');

  if (mode === 'subscribe' && verifyToken === env.WHATSAPP_VERIFY_TOKEN) {
    console.log('Webhook verified successfully');
    return new Response(challenge, { status: 200, headers: corsHeaders });
  }

  console.warn('Webhook verification failed', { mode, verifyToken });
  return new Response('Forbidden', { status: 403, headers: corsHeaders });
}

async function handleWebhook(request, env, ctx, corsHeaders) {
  try {
    // Verify signature
    const signature = request.headers.get('X-Hub-Signature-256');
    const body = await request.arrayBuffer();
    
    if (env.META_APP_SECRET && signature) {
      const isValid = await verifySignature(body, signature, env.META_APP_SECRET);
      if (!isValid) {
        console.warn('Invalid signature');
        return new Response('Invalid signature', { status: 401, headers: corsHeaders });
      }
    }

    const data = JSON.parse(new TextDecoder().decode(body));
    console.log('Received webhook:', JSON.stringify(data).slice(0, 500));

    // Process messages
    const results = await processMessages(data, env);
    
    // Trigger GitHub Actions if new photos
    if (results.newPhotos > 0) {
      ctx.waitUntil(triggerGitHubActions(env, results));
    }

    return new Response(JSON.stringify({ status: 'ok', ...results }), {
      status: 200,
      headers: { ...corsHeaders, 'Content-Type': 'application/json' }
    });

  } catch (error) {
    console.error('Webhook error:', error);
    return new Response(JSON.stringify({ error: error.message }), {
      status: 500,
      headers: { ...corsHeaders, 'Content-Type': 'application/json' }
    });
  }
}

async function processMessages(data, env) {
  let newPhotos = 0;
  let processed = 0;

  const entry = data.entry || [];
  for (const e of entry) {
    const changes = e.changes || [];
    for (const change of changes) {
      const value = change.value || {};
      const messages = value.messages || [];

      for (const msg of messages) {
        processed++;
        const from = msg.from || '';
        
        // Check if from catalogue number
        const cataloguePhones = (env.CATALOGUE_PHONES || '').split(',').map(s => s.trim());
        if (cataloguePhones.length > 0 && !cataloguePhones.includes(from)) {
          console.log(`Ignoring non-catalogue number: ${from}`);
          continue;
        }

        if (msg.type === 'image') {
          await saveImage(msg, env);
          newPhotos++;
        } else if (msg.type === 'text') {
          console.log(`Text from ${from}: ${msg.text?.body?.slice(0, 100)}`);
          // Could store text for matching with photos
        }
      }
    }
  }

  return { newPhotos, processed };
}

async function saveImage(msg, env) {
  const mediaId = msg.image?.id;
  const mimeType = msg.image?.mime_type || 'image/jpeg';
  const ext = mimeType.split('/')[1] === 'jpeg' ? 'jpg' : mimeType.split('/')[1];
  
  // Get download URL from Meta
  const mediaUrl = await getMediaUrl(mediaId, env.WHATSAPP_ACCESS_TOKEN);
  
  // Download image
  const imageResp = await fetch(mediaUrl);
  const imageData = await imageResp.arrayBuffer();
  
  // Generate filename: phone_msgid_timestamp.ext
  const filename = `${msg.from}_${msg.id}_${msg.timestamp}.${ext}`;
  
  // Save to R2
  await env.PADMAYRA_BUCKET.put(`source/${filename}`, imageData, {
    httpMetadata: { contentType: mimeType },
    customMetadata: {
      from: msg.from,
      msgId: msg.id,
      timestamp: msg.timestamp,
    }
  });
  
  console.log(`Saved to R2: source/${filename}`);
}

async function getMediaUrl(mediaId, accessToken) {
  const resp = await fetch(`https://graph.facebook.com/v18.0/${mediaId}`, {
    headers: { 'Authorization': `Bearer ${accessToken}` }
  });
  const data = await resp.json();
  return data.url;
}

async function verifySignature(body, signature, secret) {
  const key = await crypto.subtle.importKey(
    'raw',
    new TextEncoder().encode(secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  );
  const sig = await crypto.subtle.sign('HMAC', key, body);
  const expected = 'sha256=' + Array.from(new Uint8Array(sig))
    .map(b => b.toString(16).padStart(2, '0'))
    .join('');
  return signature === expected;
}

async function triggerGitHubActions(env, results) {
  try {
    const repo = env.GITHUB_REPO; // e.g., "username/padmayra-ai-pipeline"
    const token = env.GITHUB_TOKEN; // GitHub Personal Access Token with repo scope
    
    const resp = await fetch(`https://api.github.com/repos/${repo}/dispatches`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/vnd.github+json',
        'Content-Type': 'application/json',
        'X-GitHub-Api-Version': '2022-11-28'
      },
      body: JSON.stringify({
        event_type: 'new_whatsapp_photo',
        client_payload: {
          new_photos: results.newPhotos,
          timestamp: new Date().toISOString(),
          trigger: 'webhook'
        }
      })
    });

    if (resp.ok) {
      console.log('GitHub Actions triggered successfully');
    } else {
      const err = await resp.text();
      console.error('Failed to trigger GitHub Actions:', err);
    }
  } catch (error) {
    console.error('GitHub trigger error:', error);
  }
}