"use client";

import React, { useState, useEffect, useCallback } from "react";
import { useAuth } from "@/lib/contexts/AuthContext";
import { useRouter } from "next/navigation";
import {
  checkPetPermission,
  getMyPet,
  adoptPet,
  petAction,
  getPetTypes,
  getAllPetPermissions,
  grantPetPermission,
  revokePetPermission,
  type PetInfo,
  type PetTypeInfo,
  type UserPetPermission,
} from "@/lib/api/pet";
import {
  Heart,
  Zap,
  Brain,
  Users,
  Sparkles,
  Cookie,
  Hand,
  Play as PlayIcon,
  Crown,
  Lock,
  ChevronLeft,
  UserPlus,
  UserMinus,
  Star,
  Trophy,
} from "lucide-react";

export default function PetPage() {
  const { user, isInitialized } = useAuth();
  const router = useRouter();

  const [permission, setPermission] = useState<{
    has_permission: boolean;
    is_admin: boolean;
    reason: string;
  } | null>(null);
  const [pet, setPet] = useState<PetInfo | null>(null);
  const [petTypes, setPetTypes] = useState<PetTypeInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  // 领养表单
  const [showAdoptForm, setShowAdoptForm] = useState(false);
  const [petName, setPetName] = useState("");
  const [selectedType, setSelectedType] = useState("pixel_fox");

  // 管理员面板
  const [showAdminPanel, setShowAdminPanel] = useState(false);
  const [permissions, setPermissions] = useState<UserPetPermission[]>([]);
  const [grantUserId, setGrantUserId] = useState("");

  // 动画状态
  const [isAnimating, setIsAnimating] = useState(false);
  const [animType, setAnimType] = useState<"idle" | "feed" | "pet" | "play">("idle");

  const loadData = useCallback(async () => {
    if (!user) return;
    try {
      setLoading(true);
      const perm = await checkPetPermission();
      setPermission(perm);

      if (perm.has_permission) {
        try {
          const myPet = await getMyPet();
          setPet(myPet);
        } catch (err: any) {
          // 404 表示还没有宠物
          if (err.response?.status !== 404) {
            console.error("获取宠物失败:", err);
          }
        }
      }

      const types = await getPetTypes();
      setPetTypes(types.types);
    } catch (err) {
      console.error("加载数据失败:", err);
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (isInitialized && !user) {
      router.push("/");
      return;
    }
    if (user) {
      loadData();
    }
  }, [user, isInitialized, router, loadData]);

  const showMessage = (msg: string) => {
    setMessage(msg);
    setTimeout(() => setMessage(null), 3000);
  };

  const handleAdopt = async () => {
    if (!petName.trim()) {
      showMessage("请给宠物起个名字");
      return;
    }
    try {
      setActionLoading(true);
      const newPet = await adoptPet(petName.trim(), selectedType);
      setPet(newPet);
      setShowAdoptForm(false);
      setPetName("");
      showMessage(`🎉 恭喜你领养了 ${newPet.name}！`);
    } catch (err: any) {
      showMessage(err.message || "领养失败");
    } finally {
      setActionLoading(false);
    }
  };

  const handleAction = async (action: "feed" | "pet" | "play") => {
    try {
      setActionLoading(true);
      setIsAnimating(true);
      setAnimType(action);

      const result = await petAction(action);
      if (result.pet) {
        setPet(result.pet);
      }
      showMessage(result.message);

      if (result.special_event) {
        setTimeout(() => showMessage(`✨ ${result.special_event}`), 1500);
      }

      if (result.leveled_up) {
        setTimeout(() => showMessage(`🎊 恭喜！${pet?.name} 升级了！`), 1000);
      }
    } catch (err: any) {
      showMessage(err.message || "操作失败");
    } finally {
      setActionLoading(false);
      setTimeout(() => {
        setIsAnimating(false);
        setAnimType("idle");
      }, 800);
    }
  };

  const loadPermissions = async () => {
    try {
      const result = await getAllPetPermissions();
      setPermissions(result.permissions);
    } catch (err) {
      console.error("加载权限列表失败:", err);
    }
  };

  const handleGrant = async () => {
    const userId = parseInt(grantUserId);
    if (isNaN(userId)) {
      showMessage("请输入有效的用户ID");
      return;
    }
    try {
      const result = await grantPetPermission(userId);
      showMessage(result.message);
      setGrantUserId("");
      loadPermissions();
    } catch (err: any) {
      showMessage(err.message || "授权失败");
    }
  };

  const handleRevoke = async (userId: number) => {
    try {
      const result = await revokePetPermission(userId);
      showMessage(result.message);
      loadPermissions();
    } catch (err: any) {
      showMessage(err.message || "撤销失败");
    }
  };

  if (!isInitialized || loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-indigo-50 to-purple-50">
        <div className="text-center">
          <div className="text-6xl animate-bounce mb-4">🥚</div>
          <p className="text-slate-600">正在加载宠物系统...</p>
        </div>
      </div>
    );
  }

  // 没有权限 - 403 禁止访问，不暴露任何宠物相关信息
  if (!permission?.has_permission) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center max-w-md mx-auto p-8">
          <div className="text-7xl font-black text-slate-200 mb-4">403</div>
          <h1 className="text-xl font-bold text-slate-700 mb-2">访问被拒绝</h1>
          <p className="text-slate-500 mb-6">您没有权限访问此页面</p>
          <button
            onClick={() => router.push("/")}
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-slate-800 text-white rounded-xl hover:bg-slate-700 transition-colors"
          >
            <ChevronLeft size={16} />
            返回首页
          </button>
        </div>
      </div>
    );
  }

  // 还没有宠物 - 领养页面
  if (!pet && !showAdoptForm) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-indigo-50 to-purple-50 p-8">
        <div className="max-w-2xl mx-auto">
          <div className="text-center mb-8">
            <div className="text-7xl mb-4">🥚</div>
            <h1 className="text-3xl font-bold text-slate-800 mb-2">领养你的数据精灵</h1>
            <p className="text-slate-600">选择一只属于你的小精灵，它会陪伴你完成每一次数据分析</p>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-8">
            {petTypes.map((type) => (
              <button
                key={type.type}
                onClick={() => {
                  setSelectedType(type.type);
                  setShowAdoptForm(true);
                }}
                className="p-6 bg-white rounded-2xl shadow-sm border-2 border-transparent hover:border-indigo-300 hover:shadow-lg transition-all text-center group"
              >
                <div className="text-5xl mb-3 group-hover:scale-110 transition-transform">{type.emoji}</div>
                <div className="font-bold text-slate-800">{type.name}</div>
                <div className="text-sm text-slate-500 mt-1">{type.desc}</div>
              </button>
            ))}
          </div>

          {permission?.is_admin && (
            <div className="text-center">
              <button
                onClick={() => {
                  setShowAdminPanel(true);
                  loadPermissions();
                }}
                className="inline-flex items-center gap-2 px-4 py-2 bg-purple-100 text-purple-700 rounded-xl hover:bg-purple-200 transition-colors"
              >
                <Crown size={16} />
                管理员权限管理
              </button>
            </div>
          )}
        </div>

        {/* 管理员面板 */}
        {showAdminPanel && (
          <AdminPanel
            permissions={permissions}
            grantUserId={grantUserId}
            setGrantUserId={setGrantUserId}
            onGrant={handleGrant}
            onRevoke={handleRevoke}
            onClose={() => setShowAdminPanel(false)}
          />
        )}

        {/* 消息提示 */}
        {message && <MessageToast message={message} />}
      </div>
    );
  }

  // 领养表单
  if (!pet && showAdoptForm) {
    const selectedPet = petTypes.find((t) => t.type === selectedType);
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-indigo-50 to-purple-50 p-8">
        <div className="bg-white rounded-3xl shadow-xl p-8 max-w-md w-full">
          <button
            onClick={() => setShowAdoptForm(false)}
            className="flex items-center gap-1 text-slate-500 hover:text-slate-700 mb-6"
          >
            <ChevronLeft size={18} />
            返回选择
          </button>

          <div className="text-center mb-6">
            <div className="text-7xl mb-4">{selectedPet?.emoji}</div>
            <h2 className="text-2xl font-bold text-slate-800">领养 {selectedPet?.name}</h2>
            <p className="text-slate-500 text-sm mt-1">{selectedPet?.desc}</p>
          </div>

          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-2">给它起个名字</label>
              <input
                type="text"
                value={petName}
                onChange={(e) => setPetName(e.target.value)}
                placeholder="例如：小狐狸"
                className="w-full px-4 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-transparent outline-none"
                maxLength={12}
              />
            </div>

            <button
              onClick={handleAdopt}
              disabled={actionLoading || !petName.trim()}
              className="w-full py-3 bg-gradient-to-r from-indigo-500 to-purple-500 text-white font-bold rounded-xl hover:from-indigo-600 hover:to-purple-600 disabled:opacity-50 transition-all"
            >
              {actionLoading ? "领养中..." : "确认领养"}
            </button>
          </div>
        </div>

        {message && <MessageToast message={message} />}
      </div>
    );
  }

  // 有宠物 - 主界面
  return (
    <div className="min-h-screen bg-gradient-to-br from-indigo-50 to-purple-50 p-4 md:p-8">
      <div className="max-w-4xl mx-auto">
        {/* 头部 */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold text-slate-800">我的数据精灵</h1>
            <p className="text-slate-500 text-sm">你的专属数据分析伙伴</p>
          </div>
          {permission?.is_admin && (
            <button
              onClick={() => {
                setShowAdminPanel(true);
                loadPermissions();
              }}
              className="inline-flex items-center gap-2 px-4 py-2 bg-purple-100 text-purple-700 rounded-xl hover:bg-purple-200 transition-colors text-sm"
            >
              <Crown size={14} />
              管理权限
            </button>
          )}
        </div>

        {/* 宠物卡片 */}
        <div className="bg-white rounded-3xl shadow-xl overflow-hidden">
          {/* 宠物展示区 */}
          <div className="relative bg-gradient-to-br from-indigo-500 via-purple-500 to-pink-500 p-8 text-white">
            {pet?.is_legendary && (
              <div className="absolute top-4 right-4 flex items-center gap-1 bg-yellow-400 text-yellow-900 px-3 py-1 rounded-full text-sm font-bold">
                <Star size={14} fill="currentColor" />
                传说精灵
              </div>
            )}

            <div className="text-center">
              <div
                className={`text-8xl md:text-9xl mb-4 transition-all duration-500 ${
                  isAnimating ? "animate-bounce scale-125" : "hover:scale-110"
                }`}
              >
                {pet?.emoji}
              </div>

              <div className="flex items-center justify-center gap-3">
                <h2 className="text-3xl font-bold">{pet?.name}</h2>
                <span className="px-3 py-1 bg-white/20 rounded-full text-sm">
                  {pet?.pet_type_name} · {pet?.evolution_name}
                </span>
              </div>

              <div className="mt-2 flex items-center justify-center gap-2 text-2xl">
                <span>{pet?.mood_emoji}</span>
                <span className="text-lg opacity-80">
                  {pet?.mood === "happy" && "开心"}
                  {pet?.mood === "excited" && "兴奋"}
                  {pet?.mood === "sleepy" && "困了"}
                  {pet?.mood === "hungry" && "饿了"}
                  {pet?.mood === "curious" && "好奇"}
                  {pet?.mood === "mysterious" && "神秘"}
                  {pet?.mood === "normal" && "平静"}
                </span>
              </div>

              {/* 等级进度 */}
              <div className="mt-4 max-w-xs mx-auto">
                <div className="flex items-center justify-between text-sm mb-1">
                  <span>Lv.{pet?.level}</span>
                  <span>
                    {pet?.experience} / {pet?.max_experience} EXP
                  </span>
                </div>
                <div className="h-2 bg-white/20 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-yellow-300 rounded-full transition-all duration-500"
                    style={{ width: `${((pet?.experience || 0) / (pet?.max_experience || 100)) * 100}%` }}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* 属性面板 */}
          <div className="p-6">
            <h3 className="font-bold text-slate-800 mb-4 flex items-center gap-2">
              <Sparkles size={18} className="text-indigo-500" />
              宠物属性
            </h3>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <StatCard
                icon={Heart}
                label="亲密度"
                value={pet?.friendship || 0}
                color="text-pink-500"
                bgColor="bg-pink-50"
              />
              <StatCard
                icon={Zap}
                label="能量值"
                value={pet?.energy || 0}
                max={100}
                color="text-amber-500"
                bgColor="bg-amber-50"
              />
              <StatCard
                icon={Brain}
                label="智力"
                value={pet?.intelligence || 0}
                color="text-blue-500"
                bgColor="bg-blue-50"
              />
              <StatCard
                icon={Heart}
                label="心情"
                value={pet?.happiness || 0}
                max={100}
                color="text-emerald-500"
                bgColor="bg-emerald-50"
              />
            </div>

            {/* 统计数据 */}
            <div className="mt-6 grid grid-cols-3 gap-4">
              <StatItem
                icon={<Users size={16} />}
                label="陪伴分析次数"
                value={pet?.total_analyses || 0}
              />
              <StatItem
                icon={<Cookie size={16} />}
                label="被喂食次数"
                value={pet?.total_feeds || 0}
              />
              <StatItem
                icon={<PlayIcon size={16} />}
                label="玩耍次数"
                value={pet?.total_plays || 0}
              />
            </div>

            {/* 分析加成 */}
            <div className="mt-6 p-4 bg-gradient-to-r from-indigo-50 to-purple-50 rounded-2xl border border-indigo-100">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Trophy size={18} className="text-indigo-500" />
                  <span className="font-medium text-slate-700">分析效果加成</span>
                </div>
                <span className="text-2xl font-bold text-indigo-600">
                  +{(((pet?.analysis_bonus || 1) - 1) * 100).toFixed(0)}%
                </span>
              </div>
              <p className="text-sm text-slate-500 mt-2">
                每次完成数据分析后，宠物会获得经验值并提升加成效果
              </p>
            </div>

            {/* 互动按钮 */}
            <div className="mt-6 grid grid-cols-3 gap-4">
              <ActionButton
                icon={Cookie}
                label="喂食"
                subLabel="+30 能量"
                onClick={() => handleAction("feed")}
                disabled={actionLoading}
                color="from-orange-400 to-amber-500"
              />
              <ActionButton
                icon={Hand}
                label="抚摸"
                subLabel="+15 心情"
                onClick={() => handleAction("pet")}
                disabled={actionLoading}
                color="from-pink-400 to-rose-500"
              />
              <ActionButton
                icon={PlayIcon}
                label="玩耍"
                subLabel="-20 能量"
                onClick={() => handleAction("play")}
                disabled={actionLoading}
                color="from-blue-400 to-indigo-500"
              />
            </div>
          </div>
        </div>
      </div>

      {/* 管理员面板 */}
      {showAdminPanel && (
        <AdminPanel
          permissions={permissions}
          grantUserId={grantUserId}
          setGrantUserId={setGrantUserId}
          onGrant={handleGrant}
          onRevoke={handleRevoke}
          onClose={() => setShowAdminPanel(false)}
        />
      )}

      {/* 消息提示 */}
      {message && <MessageToast message={message} />}
    </div>
  );
}

// ============ 子组件 ============

function StatCard({
  icon: Icon,
  label,
  value,
  max,
  color,
  bgColor,
}: {
  icon: any;
  label: string;
  value: number;
  max?: number;
  color: string;
  bgColor: string;
}) {
  return (
    <div className={`${bgColor} rounded-2xl p-4`}>
      <div className="flex items-center gap-2 mb-2">
        <Icon size={18} className={color} />
        <span className="text-sm font-medium text-slate-600">{label}</span>
      </div>
      <div className="text-2xl font-bold text-slate-800">{value}</div>
      {max && (
        <div className="mt-2 h-1.5 bg-slate-200 rounded-full overflow-hidden">
          <div
            className={`h-full rounded-full ${color.replace("text-", "bg-")}`}
            style={{ width: `${Math.min(100, (value / max) * 100)}%` }}
          />
        </div>
      )}
    </div>
  );
}

function StatItem({ icon, label, value }: { icon: React.ReactNode; label: string; value: number }) {
  return (
    <div className="text-center p-3 bg-slate-50 rounded-xl">
      <div className="flex justify-center text-slate-400 mb-1">{icon}</div>
      <div className="text-xl font-bold text-slate-800">{value}</div>
      <div className="text-xs text-slate-500">{label}</div>
    </div>
  );
}

function ActionButton({
  icon: Icon,
  label,
  subLabel,
  onClick,
  disabled,
  color,
}: {
  icon: any;
  label: string;
  subLabel: string;
  onClick: () => void;
  disabled: boolean;
  color: string;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`p-4 rounded-2xl bg-gradient-to-br ${color} text-white hover:shadow-lg hover:scale-105 transition-all disabled:opacity-50 disabled:hover:scale-100`}
    >
      <Icon size={24} className="mx-auto mb-1" />
      <div className="font-bold">{label}</div>
      <div className="text-xs opacity-80">{subLabel}</div>
    </button>
  );
}

function MessageToast({ message }: { message: string }) {
  return (
    <div className="fixed bottom-8 left-1/2 -translate-x-1/2 px-6 py-3 bg-slate-800 text-white rounded-2xl shadow-xl z-50 animate-pulse">
      {message}
    </div>
  );
}

function AdminPanel({
  permissions,
  grantUserId,
  setGrantUserId,
  onGrant,
  onRevoke,
  onClose,
}: {
  permissions: UserPetPermission[];
  grantUserId: string;
  setGrantUserId: (v: string) => void;
  onGrant: () => void;
  onRevoke: (userId: number) => void;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full max-h-[80vh] overflow-hidden">
        <div className="p-6 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Crown size={20} className="text-purple-500" />
            <h3 className="text-lg font-bold text-slate-800">宠物权限管理</h3>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600">
            ✕
          </button>
        </div>

        <div className="p-6 overflow-y-auto max-h-[60vh]">
          {/* 授权表单 */}
          <div className="mb-6 p-4 bg-purple-50 rounded-xl">
            <label className="block text-sm font-medium text-slate-700 mb-2">授予用户宠物权限</label>
            <div className="flex gap-2">
              <input
                type="number"
                value={grantUserId}
                onChange={(e) => setGrantUserId(e.target.value)}
                placeholder="输入用户 ID"
                className="flex-1 px-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-purple-500 outline-none"
              />
              <button
                onClick={onGrant}
                className="px-4 py-2 bg-purple-500 text-white rounded-lg hover:bg-purple-600 flex items-center gap-1"
              >
                <UserPlus size={16} />
                授权
              </button>
            </div>
          </div>

          {/* 权限列表 */}
          <h4 className="font-medium text-slate-700 mb-3">已有权限的用户</h4>
          {permissions.length === 0 ? (
            <div className="text-center py-8 text-slate-400">暂无已授权的用户</div>
          ) : (
            <div className="space-y-2">
              {permissions.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between p-3 bg-slate-50 rounded-xl"
                >
                  <div>
                    <div className="font-medium text-slate-800">{p.username}</div>
                    <div className="text-xs text-slate-500">
                      由 {p.granted_by_username} 授予 · {new Date(p.granted_at).toLocaleDateString()}
                    </div>
                  </div>
                  {p.is_active ? (
                    <button
                      onClick={() => onRevoke(p.user_id)}
                      className="p-2 text-red-500 hover:bg-red-50 rounded-lg"
                      title="撤销权限"
                    >
                      <UserMinus size={16} />
                    </button>
                  ) : (
                    <span className="text-xs text-slate-400">已撤销</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
