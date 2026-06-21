/**
 * 宠物数据 Hook
 */
import { useState, useEffect, useCallback } from "react";
import { checkPetPermission, getMyPet } from "@/lib/api/pet";

export interface PetData {
  name: string;
  emoji: string;
  level: number;
  mood: string;
  energy: number;
  happiness: number;
}

export function usePet() {
  const [hasPermission, setHasPermission] = useState(false);
  const [petData, setPetData] = useState<PetData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchPetData = useCallback(async () => {
    try {
      setLoading(true);

      // 检查权限
      const perm = await checkPetPermission();
      setHasPermission(perm.has_permission);

      if (!perm.has_permission) {
        setPetData(null);
        return;
      }

      // 获取宠物信息
      try {
        const pet = await getMyPet();
        setPetData({
          name: pet.name,
          emoji: pet.emoji,
          level: pet.level,
          mood: pet.mood,
          energy: pet.energy,
          happiness: pet.happiness,
        });
      } catch (err: any) {
        // 404 表示还没有宠物，正常情况
        if (err.response?.status !== 404) {
          console.error("获取宠物信息失败:", err);
        }
        setPetData(null);
      }
    } catch (err: any) {
      console.error("检查宠物权限失败:", err);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchPetData();

    // 每 30 秒刷新一次宠物状态
    const interval = setInterval(fetchPetData, 30000);
    return () => clearInterval(interval);
  }, [fetchPetData]);

  return {
    hasPermission,
    petData,
    loading,
    error,
    refresh: fetchPetData,
  };
}
