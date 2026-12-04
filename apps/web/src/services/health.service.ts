import { ApiClient } from "@/lib/api-client";
import type { ApiHealth } from "@/types";

export class HealthService {
	static async getHealth() {
		return ApiClient.get<ApiHealth>("/api/health");
	}
}
