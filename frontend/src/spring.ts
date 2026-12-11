import { onBeforeUnmount, ref } from 'vue'

export const reduceMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** Position and velocity survive retargeting, including a pointer taking over mid-flight. */
export function useSpring(initial: number, stiffness = 260, damping = 25, tolerance = 0.01) {
  const value = ref(initial)
  let speed = 0
  let target = initial
  let frame = 0
  let previous = 0
  function stop() {
    cancelAnimationFrame(frame)
    frame = 0
  }
  function tick(time: number) {
    let dt = Math.min((time - previous) / 1000, 0.05)
    previous = time
    while (dt > 0) {
      const step = Math.min(dt, 1 / 120)
      speed += ((target - value.value) * stiffness - speed * damping) * step
      value.value += speed * step
      dt -= step
    }
    if (reduceMotion() || (Math.abs(target - value.value) < tolerance && Math.abs(speed) < tolerance * 5)) {
      set(target)
    } else frame = requestAnimationFrame(tick)
  }
  function set(position: number, velocity = 0) {
    stop()
    value.value = position
    speed = velocity
  }
  function to(position: number, velocity = speed) {
    target = position
    speed = velocity
    if (reduceMotion()) return set(position)
    if (!frame) {
      previous = performance.now()
      frame = requestAnimationFrame(tick)
    }
  }
  onBeforeUnmount(stop)
  return { value, stop, set, to, velocity: () => speed }
}
