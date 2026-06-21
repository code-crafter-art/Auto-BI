'use client';

import { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Achievement } from '@/lib/fun/easterEggs';

interface AchievementPopupProps {
  achievement: Achievement | null;
  onClose: () => void;
}

export default function AchievementPopup({ achievement, onClose }: AchievementPopupProps) {
  const [isVisible, setIsVisible] = useState(false);

  useEffect(() => {
    if (achievement) {
      setIsVisible(true);
      const timer = setTimeout(() => {
        setIsVisible(false);
        setTimeout(onClose, 300);
      }, 4000);
      return () => clearTimeout(timer);
    }
  }, [achievement, onClose]);

  if (!achievement) return null;

  return (
    <AnimatePresence>
      {isVisible && (
        <motion.div
          initial={{ opacity: 0, y: -100, scale: 0.8 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -100, scale: 0.8 }}
          transition={{ type: 'spring', bounce: 0.5, duration: 0.6 }}
          className="fixed top-4 right-4 z-[100] pointer-events-none"
        >
          <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-yellow-400 via-amber-500 to-orange-500 p-1 shadow-2xl">
            <div className="relative rounded-xl bg-white p-4 pr-8">
              {/* 闪光特效 */}
              <div className="absolute inset-0 bg-gradient-to-r from-transparent via-yellow-200/30 to-transparent animate-shimmer" />

              <div className="flex items-start gap-3">
                {/* 图标 */}
                <motion.div
                  animate={{ rotate: [0, -10, 10, -10, 0], scale: [1, 1.2, 1] }}
                  transition={{ duration: 1, repeat: Infinity, repeatDelay: 2 }}
                  className="flex-shrink-0"
                >
                  <div className="w-14 h-14 rounded-xl bg-gradient-to-br from-yellow-100 to-amber-200 flex items-center justify-center text-3xl shadow-inner">
                    {achievement.icon}
                  </div>
                </motion.div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-amber-600 uppercase tracking-wider">
                      🏆 成就解锁！
                    </span>
                  </div>
                  <h3 className="mt-1 text-lg font-black text-gray-900 tracking-tight">
                    {achievement.name}
                  </h3>
                  <p className="mt-1 text-sm text-gray-600 leading-relaxed">
                    {achievement.description}
                  </p>
                </div>
              </div>

              {/* 底部彩带装饰 */}
              <div className="mt-3 flex gap-1 overflow-hidden rounded-lg">
                {Array.from({ length: 8 }).map((_, i) => (
                  <div
                    key={i}
                    className="h-1 flex-1"
                    style={{
                      backgroundColor: ['#FFD700', '#FFA500', '#FF6B6B', '#4ECDC4', '#45B7D1', '#96CEB4', '#FFEAA7', '#DDA0DD'][i]
                    }}
                  />
                ))}
              </div>
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
