"use client";

import { Skeleton } from "@repo/ui/components/skeleton";
import AlertMessage from "@repo/ui/general/AlertMessage";
import LoadingButton from "@repo/ui/general/LoadingButton";
import { Database, Server, Sparkles } from "lucide-react";
import { APP_NAME } from "@/constants";
import { useApiHealth } from "@/queries";
import { StatCard } from "./StatCard.view";

const SKELETON_KEYS = ["api", "database", "pgvector"];

export const DashboardOverview = () => {
	const {
		data: health,
		isPending,
		isError,
		error,
		isFetching,
		refetch,
	} = useApiHealth();

	return (
		<div className="space-y-6">
			<div className="space-y-1">
				<h1 className="text-2xl font-semibold">{APP_NAME}</h1>
				<p className="text-muted-foreground text-sm">
					Status of the FastAPI backend and its Postgres database.
				</p>
			</div>

			{isPending && (
				<div className="grid gap-4 sm:grid-cols-3" aria-busy="true">
					{SKELETON_KEYS.map((key) => (
						<Skeleton
							key={key}
							className="h-32 rounded-xl"
							data-testid="stat-skeleton"
						/>
					))}
				</div>
			)}

			{isError && (
				<div className="space-y-3">
					<AlertMessage variant="destructive" message={error.message} />
					<LoadingButton
						variant="outline"
						size="sm"
						isLoading={isFetching}
						onClick={() => refetch()}
					>
						Retry
					</LoadingButton>
				</div>
			)}

			{health && (
				<div className="grid gap-4 sm:grid-cols-3">
					<StatCard icon={Server} label="API" value="Online" hint="FastAPI" />
					<StatCard
						icon={Database}
						label="Database"
						value={health.database.connected ? "Connected" : "Unreachable"}
						hint="PostgreSQL"
					/>
					<StatCard
						icon={Sparkles}
						label="pgvector"
						value={health.database.pgvector_version ?? "Not installed"}
						hint="Vector store for RAG"
					/>
				</div>
			)}
		</div>
	);
};
