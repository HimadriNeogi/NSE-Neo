import { useEffect, useRef } from 'react'

interface Flake {
  x: number
  y: number
  radius: number
  speedY: number
  driftX: number
  swayAmp: number
  swayFreq: number
  phase: number
  opacity: number
}

export function Snowfall() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const mediaQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
    if (mediaQuery.matches) return

    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    let width = window.innerWidth
    let height = window.innerHeight
    let dpr = Math.min(window.devicePixelRatio || 1, 2)
    let flakes: Flake[] = []
    let rafId = 0
    let lastTime = performance.now()

    const createFlake = (randomY: boolean): Flake => {
      // Depth factor: 0 (distant, tiny, very slow) to 1 (closer, small, slightly faster)
      const depth = Math.random()
      return {
        x: Math.random() * width,
        y: randomY ? Math.random() * height : -4,
        radius: 0.75 + depth * 1.45, // 0.75px to 2.2px small snowflakes
        speedY: 12 + depth * 22, // 12 to 34 px/s slow fall
        driftX: -4 + Math.random() * 10, // gentle ambient breeze
        swayAmp: 6 + depth * 12,
        swayFreq: 0.4 + Math.random() * 0.6,
        phase: Math.random() * Math.PI * 2,
        opacity: 0.16 + depth * 0.36,
      }
    }

    const resize = () => {
      width = window.innerWidth
      height = window.innerHeight
      dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = Math.floor(width * dpr)
      canvas.height = Math.floor(height * dpr)
      canvas.style.width = `${width}px`
      canvas.style.height = `${height}px`
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

      const targetCount = Math.max(28, Math.min(75, Math.floor((width * height) / 24000)))
      if (flakes.length === 0) {
        flakes = Array.from({ length: targetCount }, () => createFlake(true))
      } else if (flakes.length < targetCount) {
        while (flakes.length < targetCount) flakes.push(createFlake(true))
      } else if (flakes.length > targetCount) {
        flakes.length = targetCount
      }
    }

    resize()
    window.addEventListener('resize', resize)

    const tick = (now: number) => {
      const dt = Math.min((now - lastTime) / 1000, 0.05)
      lastTime = now

      ctx.clearRect(0, 0, width, height)

      for (let i = 0; i < flakes.length; i++) {
        const f = flakes[i]
        f.phase += f.swayFreq * dt
        f.y += f.speedY * dt
        f.x += (f.driftX + Math.sin(f.phase) * f.swayAmp) * dt

        if (f.y > height + 6) {
          flakes[i] = createFlake(false)
          continue
        }
        if (f.x > width + 6) f.x = -6
        else if (f.x < -6) f.x = width + 6

        ctx.beginPath()
        ctx.arc(f.x, f.y, f.radius, 0, Math.PI * 2)
        ctx.fillStyle = `rgba(244, 244, 246, ${f.opacity.toFixed(3)})`
        ctx.fill()
      }

      rafId = window.requestAnimationFrame(tick)
    }

    rafId = window.requestAnimationFrame(tick)

    return () => {
      window.cancelAnimationFrame(rafId)
      window.removeEventListener('resize', resize)
    }
  }, [])

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-30"
    />
  )
}
