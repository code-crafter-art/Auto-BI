'use client';

import { motion } from 'framer-motion';
import { useEffect, useState } from 'react';

interface SecretResponseProps {
  effect: string;
  message: string;
  emoji: string;
  onComplete: () => void;
}

export default function SecretResponse({ effect, message, emoji, onComplete }: SecretResponseProps) {
  const [displayText, setDisplayText] = useState('');

  // 打字机效果
  useEffect(() => {
    let index = 0;
    const timer = setInterval(() => {
      if (index < message.length) {
        setDisplayText(message.slice(0, index + 1));
        index++;
      } else {
        clearInterval(timer);
        setTimeout(onComplete, 2000);
      }
    }, 30);
    return () => clearInterval(timer);
  }, [message, onComplete]);

  // 赛博朋克效果
  if (effect === 'cyberpunk') {
    return (
      <motion.div
        initial={{ opacity: 0, scale: 0.9 }}
        animate={{ opacity: 1, scale: 1 }}
        className="my-4 p-4 rounded-xl bg-gradient-to-r from-cyan-900 via-blue-900 to-purple-900 border border-cyan-400/50 shadow-lg shadow-cyan-500/20"
      >
        <div className="flex items-center gap-3">
          <span className="text-3xl animate-pulse">{emoji}</span>
          <div className="flex-1">
            <p className="font-mono text-cyan-300 text-sm tracking-wide">
              {displayText}
              <span className="inline-block w-2 h-5 bg-cyan-400 ml-0.5 animate-pulse" />
            </p>
            <div className="mt-2 flex gap-1">
              {Array.from({ length: 8 }).map((_, i) => (
                <motion.div
                  key={i}
                  className="h-1 w-4 bg-cyan-400 rounded-full"
                  animate={{ opacity: [0.3, 1, 0.3] }}
                  transition={{ duration: 1, delay: i * 0.15, repeat: Infinity }}
                />
              ))}
            </div>
          </div>
        </div>
      </motion.div>
    );
  }

  // Matrix 效果
  if (effect === 'matrix' || effect === 'redpill') {
    return (
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        className="my-4 p-4 rounded-xl bg-black border border-green-500/50 shadow-lg shadow-green-500/20"
      >
        <div className="flex items-start gap-3">
          <span className="text-2xl">{emoji}</span>
          <p className="font-mono text-green-400 text-sm leading-relaxed">
            {displayText}
            <span className="inline-block w-2 h-4 bg-green-400 ml-0.5 animate-pulse" />
          </p>
        </div>
      </motion.div>
    );
  }

  // 跳舞效果
  if (effect === 'dance') {
    return (
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="my-4 p-4 rounded-xl bg-gradient-to-r from-pink-100 via-purple-100 to-blue-100 border border-pink-300"
      >
        <div className="text-center">
          <motion.div
            animate={{
              rotate: [0, -10, 10, -10, 0],
              scale: [1, 1.1, 1]
            }}
            transition={{ duration: 0.5, repeat: Infinity }}
            className="text-5xl mb-3"
          >
            💃🕺🎵
          </motion.div>
          <p className="text-purple-700 font-semibold text-lg">
            {displayText}
          </p>
        </div>
      </motion.div>
    );
  }

  // 默认效果
  return (
    <motion.div
      initial={{ opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      className="my-4 p-4 rounded-xl bg-gradient-to-r from-amber-50 to-yellow-50 border border-amber-200 shadow-sm"
    >
      <div className="flex items-start gap-3">
        <span className="text-2xl">{emoji}</span>
        <p className="text-amber-800 font-medium leading-relaxed flex-1">
          {displayText}
          <span className="inline-block w-1.5 h-4 bg-amber-400 ml-1 animate-pulse rounded-sm" />
        </p>
      </div>
    </motion.div>
  );
}
