import { useQuery } from "@tanstack/react-query";
import { HealthService } from "@/services";

export const healthKeys = {
	api: ["health", "api"],
};

export const useApiHealth = () =>
	useQuery({
		queryKey: healthKeys.api,
		queryFn: () => HealthService.getHealth(),
	});
