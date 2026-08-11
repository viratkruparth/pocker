(function(){
  const usernameEl = document.getElementById('username')
  const roomEl = document.getElementById('room')
  const createBtn = document.getElementById('create')
  const joinBtn = document.getElementById('join')
  const lobby = document.getElementById('lobby')
  const roomLabel = document.getElementById('roomLabel')
  const playersEl = document.getElementById('players')
  const chatEl = document.getElementById('chat')
  const msgEl = document.getElementById('msg')
  const sendBtn = document.getElementById('send')
  const inviteBtn = document.getElementById('invite')
  const startBtn = document.getElementById('start')
  const voiceBtn = document.getElementById('voiceBtn')
  const voiceStatus = document.getElementById('voiceStatus')

  let ws = null
  let myName = ''
  let myRoom = ''

  function genRoom(){
    return Math.random().toString(36).slice(2,9)
  }

  createBtn.onclick = async ()=>{
    try{
      const res = await fetch(`/create_room`)
      const j = await res.json()
      roomEl.value = j.room
      alert('Room created: '+j.room)
    }catch(e){
      roomEl.value = genRoom()
    }
  }

  joinBtn.onclick = ()=>{
    if(!usernameEl.value) return alert('Enter username')
    if(!roomEl.value) return alert('Enter or create a room')
    myName = usernameEl.value
    myRoom = roomEl.value
    connectWs()
  }

  function appendChat(text, cls){
    const d = document.createElement('div')
    d.className = 'message' + (cls? ' '+cls : '')
    d.innerHTML = text
    chatEl.appendChild(d)
    chatEl.scrollTop = chatEl.scrollHeight
  }

  function updatePlayers(list, host){
    playersEl.innerHTML = ''
    list.forEach(item=>{
      const nameStr = typeof item === 'string' ? item : (item.name || '')
      const ready = typeof item === 'object' ? !!item.ready : false
      const card = document.createElement('div')
      card.className = 'player-card'
      const avatar = document.createElement('div')
      avatar.className = 'avatar'
      avatar.innerText = nameStr.slice(0,2).toUpperCase()
      const meta = document.createElement('div')
      meta.className = 'player-meta'
      const name = document.createElement('div')
      name.className = 'player-name'
      name.innerText = nameStr + (nameStr===myName? ' (you)':'')
      const badge = document.createElement('div')
      badge.className = 'host-badge'
      badge.innerText = nameStr===host? 'Host' : ''
      if(ready){
        const r = document.createElement('span')
        r.className = 'ready-badge'
        r.innerText = 'Ready'
        badge.style.marginRight = '6px'
        meta.appendChild(r)
      }
      // chips demo (3 chips stacked)
      const chips = document.createElement('div')
      chips.className = 'chips'
      ['red','green','yellow'].forEach(c=>{
        const ch = document.createElement('div')
        ch.className = 'chip '+c
        chips.appendChild(ch)
      })
      meta.appendChild(name)
      meta.appendChild(badge)
      meta.appendChild(chips)
      card.appendChild(avatar)
      card.appendChild(meta)
      playersEl.appendChild(card)
    })
    // host control
    startBtn.disabled = host !== myName
  }

  function connectWs(){
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const url = `${proto}://${location.host}/ws/${encodeURIComponent(myRoom)}/${encodeURIComponent(myName)}`
    ws = new WebSocket(url)
    ws.onopen = ()=>{
      roomLabel.innerText = myRoom
      lobby.style.display = 'block'
      appendChat('Connected to room '+myRoom)
    }
    ws.onmessage = (ev)=>{
      try{
        const d = JSON.parse(ev.data)
        if(d.type === 'players'){
          updatePlayers(d.players, d.host)
          // build peer connections for voice: attempt when players update
          setupPeerConnections(d.players)
        } else if(d.type === 'chat'){
          appendChat('<span class="who">'+d.username+'</span>: '+d.text)
        } else if(d.type === 'start'){
          appendChat('Game started by '+d.by)
          playSoundForAction('start')
          document.querySelector('.chat').classList.add('pulse')
          setTimeout(()=>document.querySelector('.chat').classList.remove('pulse'),400)
        } else if(d.type === 'role'){
          appendChat('>> You are: '+d.role+' (private)')
          // show temporary toast
          alert('Role: '+d.role)
        } else if(d.type === 'invite'){
          const full = window.location.origin + d.link
          navigator.clipboard.writeText(full).then(()=>{
            alert('Invite link copied: '+full)
          })
        } else if(d.type === 'action'){
          appendChat('<span class="who">'+d.username+'</span> performed <strong>'+d.action+'</strong>')
          playSoundForAction(d.action)
          const pl = document.getElementById('players')
          pl.classList.add('pulse')
          setTimeout(()=>pl.classList.remove('pulse'),350)
        } else if(d.type === 'webrtc-offer' || d.type === 'webrtc-answer' || d.type === 'webrtc-candidate'){
          handleSignaling(d)
        }
      }catch(e){console.error(e)}
    }
    ws.onclose = ()=>{
      appendChat('Disconnected')
      startBtn.disabled = true
    }
  }

  sendBtn.onclick = ()=>{
    if(!ws) return
    const t = msgEl.value
    if(!t) return
    ws.send(JSON.stringify({type:'chat', text: t}))
    msgEl.value = ''
  }

  inviteBtn.onclick = ()=>{
    if(!ws) return
    ws.send(JSON.stringify({type:'invite'}))
  }

  startBtn.onclick = ()=>{
    if(!ws) return
    ws.send(JSON.stringify({type:'start'}))
  }

  // ready toggle
  let myReady = false
  const readyBtn = document.getElementById('ready')
  if(readyBtn){
    readyBtn.onclick = ()=>{
      if(!ws) return alert('Join a room first')
      myReady = !myReady
      readyBtn.innerText = myReady ? 'Unready' : 'Ready'
      ws.send(JSON.stringify({type:'ready', ready: myReady}))
    }
  }

  // action buttons
  function sendAction(a){
    if(!ws) return
    ws.send(JSON.stringify({type:'action', action: a}))
    playSoundForAction(a)
  }
  const betBtn = document.getElementById('bet')
  const raiseBtn = document.getElementById('raise')
  const checkBtn = document.getElementById('check')
  const foldBtn = document.getElementById('fold')
  if(betBtn) betBtn.onclick = ()=> sendAction('bet')
  if(raiseBtn) raiseBtn.onclick = ()=> sendAction('raise')
  if(checkBtn) checkBtn.onclick = ()=> sendAction('check')
  if(foldBtn) foldBtn.onclick = ()=> sendAction('fold')

  // Simple WebAudio tones for actions
  const AudioCtx = window.AudioContext || window.webkitAudioContext
  let audioCtx = null
  function ensureCtx(){ if(!audioCtx) audioCtx = new AudioCtx() }
  function playTone(freq, duration=0.12, type='sine', gain=0.12){
    try{
      ensureCtx()
      const o = audioCtx.createOscillator()
      const g = audioCtx.createGain()
      o.type = type
      o.frequency.value = freq
      g.gain.value = gain
      o.connect(g); g.connect(audioCtx.destination)
      o.start()
      o.stop(audioCtx.currentTime + duration)
    }catch(e){console.warn('audio error',e)}
  }
  function playSoundForAction(act){
    try{
      if(act==='bet'){ playTone(440,0.12,'sawtooth',0.08) }
      else if(act==='raise'){ playTone(660,0.18,'triangle',0.12) }
      else if(act==='check'){ playTone(330,0.1,'sine',0.06) }
      else if(act==='fold'){ playTone(220,0.15,'sine',0.06) }
      else if(act==='start'){ playTone(880,0.08,'sine',0.12); setTimeout(()=>playTone(660,0.08,'sine',0.12),90); setTimeout(()=>playTone(440,0.08,'sine',0.12),180) }
    }catch(e){console.warn(e)}
  }

  // --- WebRTC voice chat (peer-to-peer mesh) ---
  const pcs = {} // peer connections by peer name
  const localStreams = {audio: null}

  async function enableLocalAudio(){
    if(localStreams.audio) return localStreams.audio
    try{
      const s = await navigator.mediaDevices.getUserMedia({audio:true})
      localStreams.audio = s
      return s
    }catch(e){
      alert('Microphone access denied')
      throw e
    }
  }

  async function setupPeerConnections(players){
    // players is an array of {name, ready}
    const names = players.map(p=> typeof p === 'string' ? p : p.name ).filter(n=>n && n!==myName)
    // remove pcs for peers no longer present
    Object.keys(pcs).forEach(name=>{ if(!names.includes(name)){ pcs[name].pc.close(); delete pcs[name] }} )
    // create pc for each peer if not exists; smaller name initiates offer
    for(const peer of names){
      if(pcs[peer]) continue
      const pc = new RTCPeerConnection()
      pcs[peer] = {pc}
      // add local audio track if enabled
      if(localStreams.audio){ localStreams.audio.getTracks().forEach(t=>pc.addTrack(t, localStreams.audio)) }
      pc.ontrack = (ev)=>{
        // attach remote audio
        let el = document.getElementById('audio_'+peer)
        if(!el){ el = document.createElement('audio'); el.id = 'audio_'+peer; el.autoplay = true; el.controls = false; document.body.appendChild(el) }
        el.srcObject = ev.streams[0]
      }
      pc.onicecandidate = (ev)=>{
        if(ev.candidate){
          ws.send(JSON.stringify({type:'webrtc-candidate', target: peer, payload: ev.candidate}))
        }
      }
      // decide initiator by name order
      if(myName < peer){
        try{
          const offer = await pc.createOffer()
          await pc.setLocalDescription(offer)
          ws.send(JSON.stringify({type:'webrtc-offer', target: peer, payload: offer}))
        }catch(e){console.error(e)}
      }
    }
  }

  async function handleSignaling(msg){
    const from = msg.from
    const type = msg.type
    const payload = msg.payload
    if(!from) return
    if(!pcs[from]){
      // create pc when receiving offer
      const pc = new RTCPeerConnection()
      pcs[from] = {pc}
      if(localStreams.audio) localStreams.audio.getTracks().forEach(t=>pc.addTrack(t, localStreams.audio))
      pc.ontrack = (ev)=>{
        let el = document.getElementById('audio_'+from)
        if(!el){ el = document.createElement('audio'); el.id = 'audio_'+from; el.autoplay = true; el.controls = false; document.body.appendChild(el) }
        el.srcObject = ev.streams[0]
      }
      pc.onicecandidate = (ev)=>{
        if(ev.candidate){ ws.send(JSON.stringify({type:'webrtc-candidate', target: from, payload: ev.candidate})) }
      }
    }
    const pc = pcs[from].pc
    if(type === 'webrtc-offer'){
      await pc.setRemoteDescription(payload)
      const answer = await pc.createAnswer()
      await pc.setLocalDescription(answer)
      ws.send(JSON.stringify({type:'webrtc-answer', target: from, payload: answer}))
    } else if(type === 'webrtc-answer'){
      await pc.setRemoteDescription(payload)
    } else if(type === 'webrtc-candidate'){
      try{ await pc.addIceCandidate(payload) }catch(e){console.warn(e)}
    }
  }

  // voice button handling
  if(voiceBtn){
    voiceBtn.onclick = async ()=>{
      if(!ws) return alert('Join a room first')
      if(!localStreams.audio){
        await enableLocalAudio()
        voiceStatus.innerText = 'Voice: on'
        voiceBtn.innerText = 'Disable Voice'
        // add local tracks to existing pcs
        Object.values(pcs).forEach(obj=> localStreams.audio.getTracks().forEach(t=> obj.pc.addTrack(t, localStreams.audio)))
        // attempt to setup pc connections now
        // fetch latest players list from UI
        const players = Array.from(document.querySelectorAll('.player-card .player-name')).map(n=>({name:n.innerText.replace(' (you)','').trim()}))
        setupPeerConnections(players)
      } else {
        // disable
        localStreams.audio.getTracks().forEach(t=>t.stop())
        localStreams.audio = null
        voiceStatus.innerText = 'Voice: off'
        voiceBtn.innerText = 'Enable Voice'
      }
    }
  }

  // prefill room from ?room= in URL
  const params = new URLSearchParams(location.search)
  if(params.get('room')) roomEl.value = params.get('room')

})();
