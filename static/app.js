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
  const potEl = document.getElementById('potValue')
  const communityEl = document.getElementById('communityCards')
  const holeEl = document.getElementById('holeCards')
  const actionStatus = document.getElementById('actionStatus')
  const currentBetEl = document.getElementById('currentBet')
  const myChipsEl = document.getElementById('myChips')
  const myBetEl = document.getElementById('myBet')
  const betAmountEl = document.getElementById('betAmount')
  const betPresetsEl = document.getElementById('betPresets')
  const buyInEl = document.getElementById('buyIn')
  const betBtn = document.getElementById('bet')
  const raiseBtn = document.getElementById('raise')
  const callBtn = document.getElementById('call')
  const checkBtn = document.getElementById('check')
  const foldBtn = document.getElementById('fold')

  let ws = null
  let myName = ''
  let myRoom = ''

  function genRoom(){
    return Math.random().toString(36).slice(2,9).toUpperCase()
  }

  createBtn.onclick = async ()=>{
    try{
      const buyIn = parseInt(buyInEl.value, 10)
      const query = buyIn > 0 ? `?buy_in=${encodeURIComponent(buyIn)}` : ''
      const res = await fetch(`/create_room${query}`)
      const j = await res.json()
      roomEl.value = j.room
      buyInEl.value = j.buy_in
      alert('Room created: '+j.room+ ' with buy-in ' + j.buy_in)
    }catch(e){
      roomEl.value = genRoom()
    }
  }

  joinBtn.onclick = ()=>{
    if(!usernameEl.value) return alert('Enter your name')
    if(!roomEl.value) return alert('Enter or create a room')
    myName = usernameEl.value.trim()
    myRoom = roomEl.value.trim()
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
      const card = document.createElement('div')
      card.className = 'player-card'
      const avatar = document.createElement('div')
      avatar.className = 'avatar'
      avatar.innerText = item.name.slice(0,2).toUpperCase()
      const meta = document.createElement('div')
      meta.className = 'player-meta'
      const name = document.createElement('div')
      name.className = 'player-name'
      name.innerText = item.name + (item.name === myName ? ' (you)' : '')
      const stats = document.createElement('div')
      stats.className = 'player-stats'
      stats.innerText = `${item.chips} chips • ${item.bet} bet`
      const status = document.createElement('div')
      status.className = 'player-status'
      status.innerText = item.status === 'active' ? (item.current ? 'Your turn' : 'Active') : item.status.charAt(0).toUpperCase() + item.status.slice(1)
      if(item.name === host){
        const hostTag = document.createElement('span')
        hostTag.className = 'badge'
        hostTag.innerText = 'Host'
        status.appendChild(hostTag)
      }
      meta.appendChild(name)
      meta.appendChild(stats)
      meta.appendChild(status)
      card.appendChild(avatar)
      card.appendChild(meta)
      playersEl.appendChild(card)
    })
    startBtn.disabled = host !== myName
  }

  function setCommunity(cards){
    communityEl.innerHTML = ''
    cards.forEach(c=>{
      const card = document.createElement('div')
      card.className = 'table-card'
      card.innerText = c
      communityEl.appendChild(card)
    })
  }

  function setHole(cards){
    holeEl.innerHTML = ''
    cards.forEach(c=>{
      const card = document.createElement('div')
      card.className = 'hole-card'
      card.innerText = c
      holeEl.appendChild(card)
    })
  }

  function connectWs(){
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const url = `${proto}://${location.host}/ws/${encodeURIComponent(myRoom)}/${encodeURIComponent(myName)}`
    ws = new WebSocket(url)
    ws.onopen = ()=>{
      roomLabel.innerText = myRoom
      lobby.style.display = 'block'
      appendChat('Connected to room '+myRoom)
      actionStatus.innerText = 'Waiting for host to start the game.'
    }
    ws.onmessage = (ev)=>{
      try{
        const d = JSON.parse(ev.data)
        if(d.type === 'players'){
          updatePlayers(d.players, d.host)
          if(d.winner){
            appendChat(`<span class="who">Winner:</span> ${d.winner.join(', ')}`)
          }
        } else if(d.type === 'chat'){
          appendChat(`<span class="who">${d.username}</span>: ${d.text}`)
        } else if(d.type === 'game_state'){
          potEl.innerText = d.pot
          currentBetEl.innerText = d.current_bet
          setCommunity(d.community || [])
          if(d.bet_presets){
            betPresetsEl.innerHTML = ''
            d.bet_presets.forEach(value => {
              const btn = document.createElement('button')
              btn.type = 'button'
              btn.className = 'preset-btn'
              btn.innerText = value
              btn.onclick = () => { betAmountEl.value = value; document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('active')); btn.classList.add('active') }
              betPresetsEl.appendChild(btn)
            })
          }
          if(d.phase === 'preflop') actionStatus.innerText = 'Pre-flop: place your bet or check.'
          else if(d.phase === 'flop') actionStatus.innerText = 'Flop: more betting.'
          else if(d.phase === 'turn') actionStatus.innerText = 'Turn: final decisions.'
          else if(d.phase === 'river') actionStatus.innerText = 'River: last betting round.'
          else if(d.phase === 'showdown') actionStatus.innerText = 'Showdown: winner is announced.'
        } else if(d.type === 'private_state'){
          myChipsEl.innerText = d.my_chips
          myBetEl.innerText = d.my_bet
          setHole(d.hole || [])
          actionStatus.innerText = d.is_current ? 'Your turn to act.' : 'Waiting on other players...'
        } else if(d.type === 'invite'){
          const full = window.location.origin + d.link
          navigator.clipboard.writeText(full).then(()=> alert('Invite link copied: '+full))
        } else if(d.type === 'error'){
          appendChat(`<span class="error">${d.msg}</span>`)
        }
      }catch(e){console.error(e)}
    }
    ws.onclose = ()=>{
      appendChat('Disconnected from server.')
    }
  }

  sendBtn.onclick = ()=>{
    if(!ws) return
    const text = msgEl.value.trim()
    if(!text) return
    ws.send(JSON.stringify({type:'chat', text}))
    msgEl.value = ''
  }

  inviteBtn.onclick = ()=>{ if(ws) ws.send(JSON.stringify({type:'invite'})) }
  startBtn.onclick = ()=>{ if(ws) ws.send(JSON.stringify({type:'start'})) }

  const readyBtn = document.getElementById('ready')
  readyBtn.onclick = ()=>{
    if(!ws) return alert('Join a room first')
    ws.send(JSON.stringify({type:'ready', ready: true}))
  }

  function sendAction(action){ if(ws) ws.send(JSON.stringify({type:'action', action})) }
  function sendAmountAction(actionType){
    if(!ws) return
    const amount = parseInt(betAmountEl.value, 10)
    ws.send(JSON.stringify({type:'action', action:{type: actionType, amount: amount}}))
  }
  if(betBtn) betBtn.onclick = ()=> sendAmountAction('bet')
  if(raiseBtn) raiseBtn.onclick = ()=> sendAmountAction('raise')
  if(callBtn) callBtn.onclick = ()=> sendAction('call')
  if(checkBtn) checkBtn.onclick = ()=> sendAction('check')
  if(foldBtn) foldBtn.onclick = ()=> sendAction('fold')

  if(voiceBtn){
    voiceBtn.onclick = async ()=>{
      if(!ws) return alert('Join a room first')
      alert('Voice chat is enabled automatically in the current build.')
    }
  }

  const params = new URLSearchParams(location.search)
  if(params.get('room')) roomEl.value = params.get('room')
})();
