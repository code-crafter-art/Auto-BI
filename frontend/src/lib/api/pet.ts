/**
 * 宠物系统 API
 */
import { apiClient } from "./client";

// ============ 类型定义 ============

export interface PetPermission {
  has_permission: boolean;
  is_admin: boolean;
  reason: string;
}

export interface PetInfo {
  user_id: number;
  name: string;
  pet_type: string;
  pet_type_name: string;
  evolution: string;
  evolution_name: string;
  emoji: string;
  mood: string;
  mood_emoji: string;
  level: number;
  experience: number;
  max_experience: number;
  happiness: number;
  energy: number;
  intelligence: number;
  friendship: number;
  total_analyses: number;
  total_feeds: number;
  total_plays: number;
  birthday: string;
  is_legendary: boolean;
  owner_title: string;
  is_sleeping: boolean;
  analysis_bonus: number;
}

export interface PetActionResult {
  success: boolean;
  message: string;
  energy_gained?: number;
  happiness_gained?: number;
  energy_used?: number;
  leveled_up?: boolean;
  special_event?: string;
  pet?: PetInfo;
}

export interface PetTypeInfo {
  type: string;
  name: string;
  emoji: string;
  desc: string;
}

export interface UserPetPermission {
  id: number;
  user_id: number;
  username: string;
  granted_by: number;
  granted_by_username: string;
  granted_at: string;
  is_active: boolean;
}

// ============ API 方法 ============

/**
 * 检查宠物权限
 */
export async function checkPetPermission(): Promise<PetPermission> {
  const response = await apiClient.get<PetPermission>("/api/pet/permission");
  return response.data;
}

/**
 * 获取我的宠物
 */
export async function getMyPet(): Promise<PetInfo> {
  const response = await apiClient.get<PetInfo>("/api/pet/my");
  return response.data;
}

/**
 * 领养宠物
 */
export async function adoptPet(name: string, pet_type: string): Promise<PetInfo> {
  const response = await apiClient.post<PetInfo>("/api/pet/adopt", { name, pet_type });
  return response.data;
}

/**
 * 与宠物互动
 */
export async function petAction(action: "feed" | "pet" | "play"): Promise<PetActionResult> {
  const response = await apiClient.post<PetActionResult>("/api/pet/action", { action });
  return response.data;
}

/**
 * 获取所有宠物类型
 */
export async function getPetTypes(): Promise<{ success: boolean; types: PetTypeInfo[] }> {
  const response = await apiClient.get<{ success: boolean; types: PetTypeInfo[] }>("/api/pet/types");
  return response.data;
}

/**
 * 管理员 - 获取所有权限列表
 */
export async function getAllPetPermissions(): Promise<{
  success: boolean;
  permissions: UserPetPermission[];
}> {
  const response = await apiClient.get<{ success: boolean; permissions: UserPetPermission[] }>(
    "/api/pet/admin/permissions"
  );
  return response.data;
}

/**
 * 管理员 - 授予宠物权限
 */
export async function grantPetPermission(user_id: number): Promise<{
  success: boolean;
  message: string;
}> {
  const response = await apiClient.post<{ success: boolean; message: string }>(
    "/api/pet/admin/grant",
    { user_id }
  );
  return response.data;
}

/**
 * 管理员 - 撤销宠物权限
 */
export async function revokePetPermission(user_id: number): Promise<{
  success: boolean;
  message: string;
}> {
  const response = await apiClient.post<{ success: boolean; message: string }>(
    "/api/pet/admin/revoke",
    { user_id }
  );
  return response.data;
}
