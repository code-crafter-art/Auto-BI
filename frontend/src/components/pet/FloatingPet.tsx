"use client";

import React, { useState, useEffect, useRef, useCallback, useMemo } from "react";
import {
  Heart,
  Zap,
  Coffee,
  Gift,
  Play,
  X,
  Moon,
  Sun,
  Droplets,
  Trophy,
  Sparkles,
  Star,
  Music,
  Brain,
  Target,
} from "lucide-react";

interface FloatingPetProps {
  petInfo?: {
    name: string;
    emoji: string;
    level: number;
    mood: string;
    energy: number;
    happiness: number;
    health?: number;
    cleanliness?: number;
    exp?: number;
    is_legendary?: boolean;
  } | null;
  hasPermission: boolean;
  onOpenPetPage?: () => void;
}

// 宠物状态枚举
type PetState =
  | "idle"
  | "idle_blink"
  | "idle_look"
  | "walking"
  | "jumping"
  | "falling"
  | "landing"
  | "eating"
  | "happy"
  | "sleeping"
  | "sleeping_z"
  | "curious"
  | "playful"
  | "being_petted"
  | "dragging"
  | "bathing"
  | "dancing"
  | "thinking"
  | "excited";

// 情绪类型
type Emotion = "joyful" | "content" | "neutral" | "tired" | "sad" | "angry" | "curious";

// 粒子类型
type ParticleType = "heart" | "star" | "sparkle" | "note" | "water" | "zzz" | "spark";

interface Particle {
  id: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  maxLife: number;
  type: ParticleType;
  size: number;
  rotation: number;
}

// 成就定义
interface Achievement {
  id: string;
  name: string;
  icon: string;
  description: string;
  unlocked: boolean;
}

// 表情映射
const EYES: Record<string, string> = {
  open: "◕",
  closed: "−",
  happy: "◡",
  excited: "★",
  sleepy: "◜",
  curious: "◔",
  love: "♥",
};

const MOUTHS: Record<string, string> = {
  normal: "ω",
  happy: "◡",
  excited: "▽",
  eating: "口",
  sleeping: "一",
  curious: "ｏ",
  love: "▽",
};

export default function FloatingPet({
  petInfo,
  hasPermission,
  onOpenPetPage,
}: FloatingPetProps) {
  // ============ 核心状态 ============
  const [petState, setPetState] = useState<PetState>("idle");
  const [emotion, setEmotion] = useState<Emotion>("content");
  const [position, setPosition] = useState({ x: 0, y: 0 });
  const [velocity, setVelocity] = useState({ x: 0, y: 0 });
  const [facing, setFacing] = useState<"left" | "right">("left");
  const [isVisible, setIsVisible] = useState(true);

  // ============ 动画状态 ============
  const [eyeState, setEyeState] = useState<keyof typeof EYES>("open");
  const [mouthState, setMouthState] = useState<keyof typeof MOUTHS>("normal");
  const [bodyBounce, setBodyBounce] = useState(0);
  const [bodySquash, setBodySquash] = useState({ x: 1, y: 1 });
  const [bodyRotation, setBodyRotation] = useState(0);
  const [tailWag, setTailWag] = useState(0);

  // ============ 粒子系统 ============
  const [particles, setParticles] = useState<Particle[]>([]);
  const particleIdRef = useRef(0);

  // ============ 拖拽状态 ============
  const [isDragging, setIsDragging] = useState(false);
  const dragStartRef = useRef({ x: 0, y: 0, time: 0 });
  const lastPosRef = useRef({ x: 0, y: 0 });
  const dragVelocityRef = useRef({ x: 0, y: 0 });

  // ============ 交互状态 ============
  const [showSpeech, setShowSpeech] = useState<string | null>(null);
  const [speechType, setSpeechType] = useState<"normal" | "thought" | "shout">("normal");
  const [interactionProgress, setInteractionProgress] = useState(0);
  const [currentInteraction, setCurrentInteraction] = useState<string | null>(null);

  // ============ 成就系统 ============
  const [achievements, setAchievements] = useState<Achievement[]>([
    { id: "first_pet", name: "初次相遇", icon: "💕", description: "第一次抚摸宠物", unlocked: false },
    { id: "pet_master", name: "抚摸大师", icon: "💖", description: "抚摸宠物 100 次", unlocked: false },
    { id: "foodie", name: "小吃货", icon: "🍖", description: "喂食 50 次", unlocked: false },
    { id: "playful", name: "好玩伴", icon: "🎮", description: "玩耍 30 次", unlocked: false },
    { id: "clean_freak", name: "洁癖", icon: "🛁", description: "洗澡 20 次", unlocked: false },
    { id: "sleepy_head", name: "贪睡鬼", icon: "💤", description: "看着宠物睡 10 次", unlocked: false },
    { id: "evolution", name: "进化觉醒", icon: "✨", description: "宠物第一次进化", unlocked: false },
    { id: "legendary", name: "传说之证", icon: "👑", description: "获得传说宠物", unlocked: false },
  ]);
  const [showAchievement, setShowAchievement] = useState<Achievement | null>(null);

  // ============ 统计数据 ============
  const [stats, setStats] = useState({
    petCount: 0,
    feedCount: 0,
    playCount: 0,
    bathCount: 0,
    sleepCount: 0,
  });

  // ============ Refs ============
  const animationFrameRef = useRef<number>(0);
  const stateTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastStateChangeRef = useRef(Date.now());

  // ============ 默认宠物数据 ============
  const defaultPet = {
    name: "数据精灵",
    emoji: "🦊",
    level: 1,
    mood: "happy",
    energy: 75,
    happiness: 80,
    health: 90,
    cleanliness: 85,
    exp: 0,
    is_legendary: false,
  };

  const pet = petInfo || defaultPet;

  // ============ 对话库 ============
  const speechBubbles = useMemo(
    () => ({
      idle: [
        "工作辛苦了~ 休息一下吧 ☕",
        "你在写什么代码呀？👀",
        "这个图表好漂亮！📊",
        "加油加油！你最棒了！💪",
        "让我陪你一起分析数据吧~",
        "发现什么有趣的洞察了吗？",
      ],
      happy: [
        "哇！好开心！💕",
        "最喜欢你了！❤️",
        "和你在一起真快乐~ ✨",
        "心情超级好！🎉",
      ],
      hungry: [
        "咕噜噜~ 肚子饿了 🍖",
        "想吃点东西...",
        "有好吃的吗？",
      ],
      sleepy: [
        "好困啊... 💤",
        "我就眯一小会儿...",
        "工作... 工作不完了... zzz",
      ],
      curious: [
        "嗯？那是什么？🤔",
        "让我看看...",
        "这个数据有点意思！",
      ],
      afterPet: [
        "嘿嘿，好舒服~ 🥰",
        "再摸摸嘛~",
        "你的手好温暖！💕",
        "（开心地打滚）",
      ],
      afterFeed: [
        "真好吃！😋",
        "多谢款待！🍖",
        "吃饱了就有精神了！",
        "还...还想要！",
      ],
      afterPlay: [
        "玩得好开心！🎮",
        "下次还要陪我玩！",
        "好累但好快乐~",
      ],
    }),
    []
  );

  // ============ 工具函数 ============
  const spawnParticles = useCallback(
    (type: ParticleType, count: number, originX: number, originY: number, spread: number = 40) => {
      const newParticles: Particle[] = [];
      for (let i = 0; i < count; i++) {
        const angle = Math.random() * Math.PI * 2;
        const speed = 1 + Math.random() * 3;
        newParticles.push({
          id: particleIdRef.current++,
          x: originX + (Math.random() - 0.5) * spread * 0.5,
          y: originY + (Math.random() - 0.5) * spread * 0.5,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed - 2,
          life: 1,
          maxLife: 1,
          type,
          size: 10 + Math.random() * 10,
          rotation: Math.random() * 360,
        });
      }
      setParticles((prev) => [...prev, ...newParticles]);
    },
    []
  );

  const triggerSpeech = useCallback(
    (category: keyof typeof speechBubbles, type: "normal" | "thought" | "shout" = "normal") => {
      const messages = speechBubbles[category];
      const message = messages[Math.floor(Math.random() * messages.length)];
      setSpeechType(type);
      setShowSpeech(message);
      setTimeout(() => setShowSpeech(null), 4000);
    },
    [speechBubbles]
  );

  const unlockAchievement = useCallback((id: string) => {
    setAchievements((prev) => {
      const achievement = prev.find((a) => a.id === id);
      if (achievement && !achievement.unlocked) {
        setShowAchievement({ ...achievement, unlocked: true });
        setTimeout(() => setShowAchievement(null), 3000);
        return prev.map((a) => (a.id === id ? { ...a, unlocked: true } : a));
      }
      return prev;
    });
  }, []);

  // ============ 状态行为逻辑 ============
  const changeState = useCallback(
    (newState: PetState, duration?: number) => {
      if (stateTimerRef.current) {
        clearTimeout(stateTimerRef.current);
      }

      setPetState(newState);
      lastStateChangeRef.current = Date.now();

      // 根据状态设置表情
      switch (newState) {
        case "idle":
        case "idle_look":
          setEyeState("open");
          setMouthState("normal");
          break;
        case "idle_blink":
          setEyeState("closed");
          setMouthState("normal");
          break;
        case "happy":
        case "being_petted":
          setEyeState("love");
          setMouthState("love");
          break;
        case "eating":
          setEyeState("closed");
          setMouthState("eating");
          break;
        case "sleeping":
        case "sleeping_z":
          setEyeState("sleepy");
          setMouthState("sleeping");
          break;
        case "curious":
          setEyeState("curious");
          setMouthState("curious");
          break;
        case "excited":
        case "dancing":
          setEyeState("excited");
          setMouthState("excited");
          break;
      }

      // 状态自动切换
      if (duration) {
        stateTimerRef.current = setTimeout(() => {
          if (newState === "idle_blink") {
            changeState("idle");
          } else if (newState === "being_petted") {
            changeState("happy");
            setTimeout(() => changeState("idle"), 500);
          } else if (["happy", "eating", "dancing", "landing", "bathing"].includes(newState)) {
            changeState("idle");
          }
        }, duration);
      }
    },
    []
  );

  // ============ 动画循环 ============
  useEffect(() => {
    if (!hasPermission) return;

    let frame = 0;
    let blinkTimer = 0;
    let tailTimer = 0;

    const animate = () => {
      frame++;
      blinkTimer++;
      tailTimer++;

      // 基础弹跳动画
      if (petState === "idle" || petState === "idle_look" || petState === "curious") {
        setBodyBounce(Math.sin(frame * 0.05) * 2);
      }

      // 摇尾巴
      if (["happy", "being_petted", "excited", "dancing"].includes(petState)) {
        setTailWag(Math.sin(tailTimer * 0.3) * 20);
      } else if (petState === "idle") {
        setTailWag(Math.sin(tailTimer * 0.05) * 5);
      }

      // 眨眼
      if (blinkTimer > 180 && petState === "idle" && Math.random() > 0.98) {
        changeState("idle_blink", 150);
        blinkTimer = 0;
      }

      // 走动时的挤压效果
      if (petState === "walking") {
        setBodySquash({
          x: 1 + Math.sin(frame * 0.2) * 0.05,
          y: 1 - Math.sin(frame * 0.2) * 0.05,
        });
      } else if (!isDragging) {
        setBodySquash({ x: 1, y: 1 });
      }

      // 更新粒子
      setParticles((prev) =>
        prev
          .map((p) => ({
            ...p,
            x: p.x + p.vx,
            y: p.y + p.vy,
            vy: p.vy + (p.type === "zzz" ? -0.05 : 0.15),
            vx: p.vx * 0.98,
            life: p.life - 0.02,
            rotation: p.rotation + 2,
          }))
          .filter((p) => p.life > 0)
      );

      animationFrameRef.current = requestAnimationFrame(animate);
    };

    animationFrameRef.current = requestAnimationFrame(animate);

    return () => {
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current);
      }
    };
  }, [hasPermission, petState, isDragging, changeState]);

  // ============ AI 行为树 ============
  useEffect(() => {
    if (!hasPermission || isDragging || petState !== "idle") return;

    const aiInterval = setInterval(() => {
      if (Date.now() - lastStateChangeRef.current < 3000) return;

      const rand = Math.random();
      const isTired = pet.energy < 30;
      const isHungry = pet.happiness < 40;

      if (isTired && rand < 0.4) {
        // 累了就睡觉
        changeState("sleeping");
        triggerSpeech("sleepy", "thought");
        setTimeout(() => {
          changeState("idle");
          setStats((s) => ({ ...s, sleepCount: s.sleepCount + 1 }));
          if (stats.sleepCount >= 9) unlockAchievement("sleepy_head");
        }, 8000);
      } else if (isHungry && rand < 0.3) {
        // 饿了就提示
        triggerSpeech("hungry");
      } else if (rand < 0.15) {
        // 15% 概率走动
        changeState("walking");
        const targetX = -30 + Math.random() * 60;
        const steps = 40;
        let step = 0;
        const startX = position.x;

        const walkStep = () => {
          step++;
          if (step >= steps) {
            changeState("idle");
            return;
          }
          const t = step / steps;
          const easeT = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
          setPosition((p) => ({ ...p, x: startX + (targetX - startX) * easeT }));
          setTimeout(walkStep, 40);
        };
        walkStep();
      } else if (rand < 0.2) {
        // 5% 概率好奇
        changeState("curious", 1500);
        triggerSpeech("curious", "thought");
      } else if (rand < 0.25) {
        // 5% 概率说话
        triggerSpeech("idle");
      } else if (rand < 0.28) {
        // 3% 概率跳舞
        changeState("dancing", 2000);
        spawnParticles("note", 8, 40, 20);
      }
    }, 4000);

    return () => clearInterval(aiInterval);
  }, [hasPermission, petState, isDragging, pet.energy, pet.happiness, position.x, changeState, triggerSpeech, spawnParticles, stats.sleepCount, unlockAchievement]);

  // ============ 睡觉特效 ============
  useEffect(() => {
    if (petState !== "sleeping") return;

    const zInterval = setInterval(() => {
      spawnParticles("zzz", 1, 60, -10, 5);
    }, 800);

    return () => clearInterval(zInterval);
  }, [petState, spawnParticles]);

  // ============ 拖拽 + 物理引擎 ============
  const handleMouseDown = useCallback(
    (e: React.MouseEvent) => {
      if (!hasPermission) return;
      e.preventDefault();

      setIsDragging(true);
      changeState("dragging");
      dragStartRef.current = { x: e.clientX, y: e.clientY, time: Date.now() };
      lastPosRef.current = { x: e.clientX, y: e.clientY };
      dragVelocityRef.current = { x: 0, y: 0 };
    },
    [hasPermission, changeState]
  );

  useEffect(() => {
    if (!isDragging) return;

    const handleMouseMove = (e: MouseEvent) => {
      const dx = e.clientX - lastPosRef.current.x;
      const dy = e.clientY - lastPosRef.current.y;

      dragVelocityRef.current = { x: dx * 0.5, y: dy * 0.5 };

      setPosition((prev) => ({
        x: prev.x + dx,
        y: prev.y + dy,
      }));

      // 拖拽时的挤压效果
      setBodySquash({
        x: 1 - Math.min(0.1, Math.abs(dx) * 0.002),
        y: 1 + Math.min(0.1, Math.abs(dy) * 0.002),
      });

      lastPosRef.current = { x: e.clientX, y: e.clientY };
    };

    const handleMouseUp = (e: MouseEvent) => {
      setIsDragging(false);
      setBodySquash({ x: 1, y: 1 });

      const { x: vx, y: vy } = dragVelocityRef.current;
      const speed = Math.sqrt(vx * vx + vy * vy);

      if (speed > 5) {
        // 扔出去了！物理模拟
        changeState("falling");
        setVelocity({ x: vx, y: vy });

        let simVelocity = { x: vx, y: vy };
        let simPosition = { ...position };
        let bounces = 0;

        const simulate = () => {
          simVelocity.y += 0.4; // 重力
          simPosition.x += simVelocity.x;
          simPosition.y += simVelocity.y;

          // 底部碰撞
          if (simPosition.y > 0) {
            simPosition.y = 0;
            simVelocity.y *= -0.5;
            simVelocity.x *= 0.85;
            bounces++;

            // 落地挤压效果
            setBodySquash({ x: 1.2, y: 0.8 });
            setTimeout(() => setBodySquash({ x: 1, y: 1 }), 100);

            spawnParticles("spark", 4, 40, 50);

            // 停止条件
            if (Math.abs(simVelocity.y) < 2 && Math.abs(simVelocity.x) < 1) {
              setPosition({ x: simPosition.x, y: 0 });
              setVelocity({ x: 0, y: 0 });
              changeState("landing", 200);
              return;
            }
          }

          setPosition({ ...simPosition });
          animationFrameRef.current = requestAnimationFrame(simulate);
        };

        animationFrameRef.current = requestAnimationFrame(simulate);
      } else {
        changeState("idle");
      }
    };

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);

    return () => {
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [isDragging, position, changeState, spawnParticles]);

  // ============ 互动操作 ============
  const handlePet = useCallback(() => {
    if (isDragging) return;
    changeState("being_petted", 800);
    spawnParticles("heart", 12, 40, 30);
    triggerSpeech("afterPet");

    setStats((s) => {
      const newCount = s.petCount + 1;
      if (newCount === 1) unlockAchievement("first_pet");
      if (newCount >= 100) unlockAchievement("pet_master");
      return { ...s, petCount: newCount };
    });
  }, [isDragging, changeState, spawnParticles, triggerSpeech, unlockAchievement]);

  const handleFeed = useCallback(() => {
    changeState("eating", 1500);
    spawnParticles("heart", 6, 60, 30);
    triggerSpeech("afterFeed");

    setStats((s) => {
      const newCount = s.feedCount + 1;
      if (newCount >= 50) unlockAchievement("foodie");
      return { ...s, feedCount: newCount };
    });
  }, [changeState, spawnParticles, triggerSpeech, unlockAchievement]);

  const handlePlay = useCallback(() => {
    changeState("excited", 1500);
    spawnParticles("star", 15, 40, 30);
    spawnParticles("note", 5, 50, 20);
    triggerSpeech("afterPlay");

    setStats((s) => {
      const newCount = s.playCount + 1;
      if (newCount >= 30) unlockAchievement("playful");
      return { ...s, playCount: newCount };
    });
  }, [changeState, spawnParticles, triggerSpeech, unlockAchievement]);

  const handleBath = useCallback(() => {
    changeState("bathing", 1500);
    spawnParticles("water", 20, 40, 40);
    spawnParticles("sparkle", 8, 40, 30);

    setStats((s) => {
      const newCount = s.bathCount + 1;
      if (newCount >= 20) unlockAchievement("clean_freak");
      return { ...s, bathCount: newCount };
    });
  }, [changeState, spawnParticles, unlockAchievement]);

  // ============ 粒子渲染 ============
  const renderParticle = (p: Particle) => {
    const opacity = Math.max(0, p.life);
    const scale = 0.3 + p.life * 0.7;

    const particleIcons: Record<ParticleType, React.ReactNode> = {
      heart: <Heart size={p.size} className="text-pink-400 fill-pink-400" />,
      star: <Star size={p.size} className="text-yellow-400 fill-yellow-400" />,
      sparkle: <Sparkles size={p.size} className="text-purple-400" />,
      note: <Music size={p.size} className="text-blue-400" />,
      water: <Droplets size={p.size} className="text-cyan-400" />,
      zzz: <span style={{ fontSize: p.size }}>💤</span>,
      spark: <span style={{ fontSize: p.size }}>✨</span>,
    };

    return (
      <div
        key={p.id}
        className="absolute pointer-events-none"
        style={{
          left: p.x,
          top: p.y,
          opacity,
          transform: `scale(${scale}) rotate(${p.rotation}deg)`,
        }}
      >
        {particleIcons[p.type]}
      </div>
    );
  };

  if (!isVisible || !hasPermission) return null;

  return (
    <div
      className="fixed bottom-6 right-6 z-50"
      style={{
        transform: `translate(${position.x}px, ${position.y + bodyBounce}px)`,
      }}
    >
      {/* 全局样式 */}
      <style jsx>{`
        @keyframes speech-bounce {
          0% { transform: scale(0.8) translateY(10px); opacity: 0; }
          50% { transform: scale(1.05) translateY(-3px); }
          100% { transform: scale(1) translateY(0); opacity: 1; }
        }
        @keyframes achievement-pop {
          0% { transform: translateX(100%) scale(0.5); opacity: 0; }
          50% { transform: translateX(0) scale(1.1); }
          100% { transform: translateX(0) scale(1); opacity: 1; }
        }
        @keyframes glow-pulse {
          0%, 100% { filter: drop-shadow(0 0 8px rgba(168, 85, 247, 0.4)); }
          50% { filter: drop-shadow(0 0 20px rgba(168, 85, 247, 0.6)) drop-shadow(0 0 30px rgba(236, 72, 153, 0.3)); }
        }
        @keyframes sparkle-burst {
          0% { transform: scale(0) rotate(0deg); opacity: 1; }
          100% { transform: scale(2) rotate(180deg); opacity: 0; }
        }
      `}</style>

      {/* 粒子层 */}
      {particles.map(renderParticle)}

      {/* 成就弹窗 */}
      {showAchievement && (
        <div
          className="fixed top-20 right-6 z-[100] bg-gradient-to-r from-amber-400 via-yellow-400 to-orange-400 rounded-2xl p-4 shadow-2xl border-2 border-white"
          style={{ animation: "achievement-pop 0.5s cubic-bezier(0.34, 1.56, 0.64, 1) forwards" }}
        >
          <div className="flex items-center gap-3">
            <span className="text-4xl">{showAchievement.icon}</span>
            <div>
              <div className="text-xs text-white/80 font-bold uppercase tracking-wider">成就解锁！</div>
              <div className="text-lg font-black text-white">{showAchievement.name}</div>
              <div className="text-xs text-white/70">{showAchievement.description}</div>
            </div>
          </div>
        </div>
      )}

      {/* 对话框 */}
      {showSpeech && (
        <div
          className="absolute -top-20 left-0 right-0 z-30"
          style={{ animation: "speech-bounce 0.4s cubic-bezier(0.34, 1.56, 0.64, 1) forwards" }}
        >
          <div className="relative bg-gradient-to-br from-white via-purple-50 to-pink-50 px-5 py-3 rounded-2xl shadow-2xl border border-purple-200 max-w-xs mx-auto">
            {speechType === "thought" && (
              <>
                <div className="absolute -bottom-2 left-1/2 -translate-x-1/2 w-3 h-3 rounded-full bg-white border border-purple-200" />
                <div className="absolute -bottom-4 left-1/2 -translate-x-1/2 w-2 h-2 rounded-full bg-white border border-purple-200" />
              </>
            )}
            {speechType === "normal" && (
              <div className="absolute -bottom-2 left-1/2 -translate-x-1/2 w-0 h-0 border-l-8 border-r-8 border-t-8 border-l-transparent border-r-transparent border-t-white" />
            )}
            <p className="text-sm font-bold text-slate-700 text-center leading-relaxed">{showSpeech}</p>
          </div>
        </div>
      )}

      {/* 宠物主体容器 */}
      <div
        className="relative cursor-grab active:cursor-grabbing group"
        onMouseDown={handleMouseDown}
        onClick={(e) => !isDragging && e.detail === 1 && handlePet()}
        onDoubleClick={() => onOpenPetPage?.()}
      >
        {/* 传说光环 */}
        {pet.is_legendary && (
          <div
            className="absolute inset-0 rounded-full"
            style={{
              background: "radial-gradient(circle, rgba(251,191,36,0.3) 0%, rgba(168,85,247,0.2) 40%, transparent 70%)",
              transform: "scale(2)",
              animation: "glow-pulse 2s ease-in-out infinite",
            }}
          />
        )}

        {/* 底座阴影 */}
        <div
          className="absolute bottom-0 left-1/2 -translate-x-1/2 w-20 h-4 rounded-full blur-xl"
          style={{
            background: "radial-gradient(ellipse, rgba(107,70,193,0.4) 0%, transparent 70%)",
            transform: `translateX(-50%) scaleX(${bodySquash.x * 1.2})`,
            transition: "transform 0.1s ease",
          }}
        />

        {/* 跳跃时的地面阴影 */}
        {petState === "falling" && position.y < -50 && (
          <div
            className="absolute bottom-0 left-1/2 -translate-x-1/2 rounded-full bg-slate-400/30 blur-md"
            style={{
              width: `${Math.max(30, 80 + position.y * 0.3)}px`,
              height: `${Math.max(5, 15 + position.y * 0.05)}px`,
            }}
          />
        )}

        {/* ===== 宠物 SVG 主体 ===== */}
        <svg
          width="100"
          height="100"
          viewBox="0 0 100 100"
          style={{
            transform: `scaleX(${facing === "left" ? 1 : -1}) scaleX(${bodySquash.x}) scaleY(${bodySquash.y}) rotate(${bodyRotation}deg)`,
            transition: isDragging ? "none" : "transform 0.1s ease-out",
            filter:
              petState === "happy" || petState === "being_petted" || pet.is_legendary
                ? "drop-shadow(0 0 15px rgba(168, 85, 247, 0.5))"
                : "drop-shadow(0 4px 6px rgba(0, 0, 0, 0.1))",
            animation: petState === "dancing" ? "glow-pulse 0.5s ease-in-out infinite" : undefined,
          }}
        >
          {/* 尾巴 */}
          <g
            style={{
              transformOrigin: "25px 60px",
              transform: `rotate(${tailWag}deg)`,
              transition: "transform 0.05s ease",
            }}
          >
            <ellipse cx="15" cy="55" rx="12" ry="15" fill="#F97316" />
            <ellipse cx="12" cy="50" rx="6" ry="8" fill="#FFF7ED" />
          </g>

          {/* 身体 */}
          <ellipse cx="50" cy="65" rx="28" ry="25" fill="#F97316" />
          <ellipse cx="50" cy="70" rx="20" ry="15" fill="#FFF7ED" />

          {/* 头 */}
          <circle cx="50" cy="40" r="28" fill="#F97316" />

          {/* 耳朵 */}
          <polygon points="25,20 18,0 35,15" fill="#EA580C" />
          <polygon points="75,20 82,0 65,15" fill="#EA580C" />
          <polygon points="27,18 22,5 34,15" fill="#F97316" />
          <polygon points="73,18 78,5 66,15" fill="#F97316" />

          {/* 脸部白色区域 */}
          <ellipse cx="50" cy="48" rx="18" ry="14" fill="#FFF7ED" />

          {/* 眼睛 */}
          <g>
            {/* 左眼 */}
            <ellipse cx="38" cy="38" rx="7" ry="8" fill="white" />
            <ellipse cx="39" cy="39" rx="4" ry="5" fill="#1F2937" />
            {eyeState !== "closed" && <circle cx="40" cy="37" r="1.5" fill="white" />}
            {eyeState === "closed" && <line x1="32" y1="39" x2="44" y2="39" stroke="#1F2937" strokeWidth="2" />}
            {eyeState === "love" && (
              <>
                <text x="38" y="43" textAnchor="middle" fontSize="10" fill="#EC4899">♥</text>
              </>
            )}
            {eyeState === "excited" && (
              <>
                <text x="38" y="43" textAnchor="middle" fontSize="10" fill="#FBBF24">★</text>
              </>
            )}

            {/* 右眼 */}
            <ellipse cx="62" cy="38" rx="7" ry="8" fill="white" />
            <ellipse cx="61" cy="39" rx="4" ry="5" fill="#1F2937" />
            {eyeState !== "closed" && <circle cx="62" cy="37" r="1.5" fill="white" />}
            {eyeState === "closed" && <line x1="56" y1="39" x2="68" y2="39" stroke="#1F2937" strokeWidth="2" />}
            {eyeState === "love" && (
              <>
                <text x="62" y="43" textAnchor="middle" fontSize="10" fill="#EC4899">♥</text>
              </>
            )}
            {eyeState === "excited" && (
              <>
                <text x="62" y="43" textAnchor="middle" fontSize="10" fill="#FBBF24">★</text>
              </>
            )}
          </g>

          {/* 腮红 - 开心时显示 */}
          {(petState === "happy" || petState === "being_petted" || petState === "excited") && (
            <>
              <ellipse cx="28" cy="45" rx="6" ry="4" fill="#FDA4AF" opacity="0.6" />
              <ellipse cx="72" cy="45" rx="6" ry="4" fill="#FDA4AF" opacity="0.6" />
            </>
          )}

          {/* 嘴巴 */}
          <g>
            {mouthState === "normal" && (
              <path d="M 42 52 Q 50 58 58 52" stroke="#1F2937" strokeWidth="2.5" fill="none" strokeLinecap="round" />
            )}
            {mouthState === "happy" && (
              <path d="M 40 50 Q 50 60 60 50" stroke="#1F2937" strokeWidth="2.5" fill="none" strokeLinecap="round" />
            )}
            {mouthState === "excited" && (
              <ellipse cx="50" cy="54" rx="6" ry="5" fill="#1F2937" />
            )}
            {mouthState === "eating" && (
              <ellipse cx="50" cy="54" rx="7" ry="6" fill="#1F2937" />
            )}
            {mouthState === "sleeping" && (
              <line x1="43" y1="54" x2="57" y2="54" stroke="#1F2937" strokeWidth="2" strokeLinecap="round" />
            )}
          </g>

          {/* 鼻子 */}
          <ellipse cx="50" cy="48" rx="4" ry="3" fill="#1F2937" />

          {/* 胡须 */}
          <line x1="30" y1="50" x2="15" y2="48" stroke="#1F2937" strokeWidth="1" opacity="0.5" />
          <line x1="30" y1="54" x2="15" y2="54" stroke="#1F2937" strokeWidth="1" opacity="0.5" />
          <line x1="70" y1="50" x2="85" y2="48" stroke="#1F2937" strokeWidth="1" opacity="0.5" />
          <line x1="70" y1="54" x2="85" y2="54" stroke="#1F2937" strokeWidth="1" opacity="0.5" />

          {/* 前腿 */}
          <ellipse cx="35" cy="85" rx="8" ry="6" fill="#EA580C" />
          <ellipse cx="65" cy="85" rx="8" ry="6" fill="#EA580C" />

          {/* 洗澡时的水滴特效 */}
          {petState === "bathing" && (
            <>
              <circle cx="20" cy="30" r="4" fill="#67E8F9" opacity="0.8">
                <animate attributeName="cy" values="30;10;30" dur="1s" repeatCount="indefinite" />
              </circle>
              <circle cx="80" cy="25" r="3" fill="#67E8F9" opacity="0.8">
                <animate attributeName="cy" values="25;5;25" dur="0.8s" repeatCount="indefinite" />
              </circle>
              <circle cx="75" cy="50" r="3.5" fill="#67E8F9" opacity="0.8">
                <animate attributeName="cy" values="50;25;50" dur="1.2s" repeatCount="indefinite" />
              </circle>
            </>
          )}

          {/* 吃饭时的食物 */}
          {petState === "eating" && (
            <g>
              <circle cx="50" cy="70" r="8" fill="#92400E" />
              <text x="50" y="74" textAnchor="middle" fontSize="10">🍖</text>
            </g>
          )}
        </svg>

        {/* 等级徽章 */}
        <div className="absolute -top-1 -right-1 bg-gradient-to-br from-amber-400 via-orange-500 to-red-500 rounded-full px-2.5 py-0.5 shadow-lg border-2 border-white z-20">
          <span className="text-xs font-black text-white drop-shadow-sm">Lv.{pet.level}</span>
        </div>

        {/* 状态指示器 */}
        <div className="absolute -top-1 -left-1 flex flex-col gap-1 z-20">
          <div className="bg-gradient-to-br from-green-400 to-emerald-500 rounded-full p-1 shadow-md border-2 border-white">
            <span className="text-xs">💚</span>
          </div>
        </div>

        {/* 悬浮信息面板 */}
        <div className="absolute -top-36 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-all duration-300 pointer-events-none z-40 w-56">
          <div className="bg-gradient-to-br from-white/98 via-purple-50/95 to-pink-50/95 backdrop-blur-md rounded-3xl px-5 py-4 shadow-2xl border border-purple-200">
            {/* 名字和标题 */}
            <div className="text-center mb-3">
              <span className="font-black text-slate-800 text-xl">{pet.name}</span>
              {pet.is_legendary && <span className="ml-2">👑</span>}
              <div className="text-xs text-purple-500 font-bold mt-1">
                {pet.is_legendary ? "传说数据精灵" : "普通数据精灵"}
              </div>
            </div>

            {/* 四维属性条 */}
            <div className="space-y-2">
              <StatBar icon={<Heart size={10} />} label="心情" value={pet.happiness} color="pink" />
              <StatBar icon={<Zap size={10} />} label="能量" value={pet.energy} color="amber" />
              <StatBar icon={<Droplets size={10} />} label="清洁" value={pet.cleanliness || 85} color="cyan" />
              <StatBar icon={<Brain size={10} />} label="智慧" value={pet.level * 10} color="purple" />
            </div>

            {/* 统计数据 */}
            <div className="mt-3 pt-3 border-t border-purple-100 grid grid-cols-3 gap-2 text-center">
              <StatItem count={stats.petCount} label="抚摸" />
              <StatItem count={stats.feedCount} label="喂食" />
              <StatItem count={stats.playCount} label="玩耍" />
            </div>
          </div>
        </div>
      </div>

      {/* 互动操作栏 - 左侧 */}
      <div className="absolute top-1/2 -translate-y-1/2 -left-14 flex flex-col gap-2 opacity-0 group-hover:opacity-100 transition-all duration-300 translate-x-2 group-hover:translate-x-0">
        <ActionButton icon={<Coffee size={18} />} label="喂食" color="orange" onClick={handleFeed} />
        <ActionButton icon={<Heart size={18} />} label="抚摸" color="pink" onClick={handlePet} />
        <ActionButton icon={<Gift size={18} />} label="玩耍" color="blue" onClick={handlePlay} />
        <ActionButton icon={<Droplets size={18} />} label="洗澡" color="cyan" onClick={handleBath} />
        <ActionButton icon={<Play size={18} />} label="详情" color="purple" onClick={() => onOpenPetPage?.()} />
      </div>

      {/* 隐藏按钮 */}
      <button
        onClick={(e) => {
          e.stopPropagation();
          setIsVisible(false);
        }}
        className="absolute -top-3 -right-3 w-7 h-7 flex items-center justify-center rounded-full bg-gradient-to-br from-slate-200 to-slate-300 text-slate-500 hover:from-slate-300 hover:to-slate-400 hover:text-slate-700 transition-all duration-200 text-xs opacity-0 group-hover:opacity-100 shadow-md border border-white hover:scale-110 z-40"
        title="暂时隐藏宠物（刷新后恢复）"
      >
        <X size={14} />
      </button>
    </div>
  );
}

// ============ 子组件 ============

function StatBar({
  icon,
  label,
  value,
  color,
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
  color: "pink" | "amber" | "cyan" | "purple";
}) {
  const colors = {
    pink: "from-pink-400 to-rose-500",
    amber: "from-amber-400 to-orange-500",
    cyan: "from-cyan-400 to-blue-500",
    purple: "from-purple-400 to-violet-500",
  };

  return (
    <div className="flex items-center gap-2">
      <span className="text-slate-500">{icon}</span>
      <span className="text-xs font-medium text-slate-600 w-8">{label}</span>
      <div className="flex-1 h-2 bg-slate-200 rounded-full overflow-hidden">
        <div
          className={`h-full bg-gradient-to-r ${colors[color]} rounded-full transition-all duration-700`}
          style={{ width: `${Math.min(100, value)}%` }}
        />
      </div>
      <span className="text-xs font-bold text-slate-500 w-8 text-right">{Math.round(value)}%</span>
    </div>
  );
}

function StatItem({ count, label }: { count: number; label: string }) {
  return (
    <div>
      <div className="text-lg font-black text-purple-600">{count}</div>
      <div className="text-[10px] text-slate-500 font-medium">{label}</div>
    </div>
  );
}

function ActionButton({
  icon,
  label,
  color,
  onClick,
}: {
  icon: React.ReactNode;
  label: string;
  color: "orange" | "pink" | "blue" | "cyan" | "purple";
  onClick: (e: React.MouseEvent) => void;
}) {
  const colorClasses = {
    orange: "from-orange-100 to-amber-100 text-orange-500 hover:from-orange-200 hover:to-amber-200 border-orange-200",
    pink: "from-pink-100 to-rose-100 text-pink-500 hover:from-pink-200 hover:to-rose-200 border-pink-200",
    blue: "from-blue-100 to-indigo-100 text-blue-500 hover:from-blue-200 hover:to-indigo-200 border-blue-200",
    cyan: "from-cyan-100 to-blue-100 text-cyan-500 hover:from-cyan-200 hover:to-blue-200 border-cyan-200",
    purple: "from-purple-100 to-violet-100 text-purple-500 hover:from-purple-200 hover:to-violet-200 border-purple-200",
  };

  return (
    <button
      onClick={onClick}
      className={`w-11 h-11 flex items-center justify-center rounded-2xl bg-gradient-to-br ${colorClasses[color]} transition-all duration-200 shadow-lg hover:shadow-xl hover:scale-110 border-2 group relative`}
      title={label}
    >
      {icon}
      <span className="absolute -left-16 top-1/2 -translate-y-1/2 bg-slate-800 text-white text-xs px-2 py-1 rounded-lg opacity-0 group-hover:opacity-100 whitespace-nowrap pointer-events-none transition-opacity z-50">
        {label}
      </span>
    </button>
  );
}
