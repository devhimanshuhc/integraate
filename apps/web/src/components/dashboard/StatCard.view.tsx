import {
	Card,
	CardContent,
	CardDescription,
	CardHeader,
	CardTitle,
} from "@repo/ui/components/card";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

interface StatCardProps {
	icon: LucideIcon;
	label: string;
	value: ReactNode;
	hint?: ReactNode;
}

export const StatCard = ({ icon: Icon, label, value, hint }: StatCardProps) => (
	<Card>
		<CardHeader>
			<CardDescription className="flex items-center gap-2">
				<Icon className="size-4" />
				{label}
			</CardDescription>
			<CardTitle className="text-xl font-semibold">{value}</CardTitle>
		</CardHeader>
		{hint && (
			<CardContent className="text-muted-foreground text-sm">
				{hint}
			</CardContent>
		)}
	</Card>
);
