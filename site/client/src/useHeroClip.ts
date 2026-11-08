import { useCallback, useEffect, useRef, useState } from "react";

/**
 * The hero's video: a recorded episode, frame by frame (web/scripts/site-hero-video.mjs). These numbers must match that
 * script: they turn the video's position into the simulator's clock.
 */
const CLIP = { startMin: 30, endMin: 345 };
/** How long the fade to the still picture and the pause before the next run take, in ms. */
const REST_MS = 1500;

function formatClock(minutes: number): string {
  const whole = Math.round(minutes);
  return `T+${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/**
 * Plays the clip on large screens only (a phone shows the still picture: the map is dimmed behind the text there, so
 * the download buys nothing) and never under "reduce motion". The clip ends on the same frame as the still picture
 * underneath it, so it can fade away to that picture and start over.
 *
 * The clock and progress bar change on every frame, so they are written straight to the DOM through refs, without a
 * React render each time.
 */
export function useHeroClip() {
  const [enabled, setEnabled] = useState(false);
  const [visible, setVisible] = useState(false);
  const [paused, setPaused] = useState(false);

  const videoRef = useRef<HTMLVideoElement>(null);
  const clockRef = useRef<HTMLSpanElement>(null);
  const barRef = useRef<HTMLSpanElement>(null);
  const userPaused = useRef(false);
  const onScreen = useRef(true);
  const restarting = useRef(false);
  const restTimer = useRef(0);

  useEffect(() => {
    setEnabled(window.matchMedia("(min-width: 1024px) and (prefers-reduced-motion: no-preference)").matches);
  }, []);

  /** Plays unless the visitor paused it, the hero is off screen, or the clip is resting at its end. */
  const tryPlay = useCallback(() => {
    const video = videoRef.current;
    if (video && !userPaused.current && onScreen.current && !video.ended) {
      video.play().catch(() => {}); // a browser may refuse autoplay: the still picture simply stays
    }
  }, []);

  // Each frame, read the video's position and write the clock and the bar.
  useEffect(() => {
    if (!enabled) return;
    let frame = 0;
    const tick = () => {
      const video = videoRef.current;
      if (video && video.duration) {
        const progress = Math.min(1, video.currentTime / video.duration);
        if (clockRef.current) clockRef.current.textContent = formatClock(CLIP.startMin + progress * (CLIP.endMin - CLIP.startMin));
        if (barRef.current) barRef.current.style.transform = `scaleX(${progress})`;
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [enabled]);

  // Stop decoding video while the hero is scrolled out of view.
  useEffect(() => {
    const video = videoRef.current;
    if (!enabled || !video) return;
    const observer = new IntersectionObserver(([entry]) => {
      onScreen.current = entry.isIntersecting;
      if (entry.isIntersecting) tryPlay();
      else video.pause();
    });
    observer.observe(video);
    return () => {
      observer.disconnect();
      window.clearTimeout(restTimer.current);
    };
  }, [enabled, tryPlay]);

  const onCanPlay = useCallback(() => {
    if (!restarting.current) {
      setVisible(true);
      tryPlay();
    }
  }, [tryPlay]);

  const onEnded = useCallback(() => {
    setVisible(false);
    restTimer.current = window.setTimeout(() => {
      restarting.current = true;
      if (videoRef.current) videoRef.current.currentTime = 0; // finishes in onSeeked
    }, REST_MS);
  }, []);

  /** Back at the first frame: only now fade in, so the last frame never flashes. */
  const onSeeked = useCallback(() => {
    if (!restarting.current) return;
    restarting.current = false;
    setVisible(true);
    tryPlay();
  }, [tryPlay]);

  const toggle = useCallback(() => {
    userPaused.current = !userPaused.current;
    setPaused(userPaused.current);
    if (userPaused.current) videoRef.current?.pause();
    else tryPlay();
  }, [tryPlay]);

  return { enabled, visible, paused, toggle, videoRef, clockRef, barRef, onCanPlay, onEnded, onSeeked, finalClock: formatClock(CLIP.endMin) };
}
