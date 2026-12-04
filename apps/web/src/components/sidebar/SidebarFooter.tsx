import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuTrigger,
} from "@repo/ui/components/dropdown-menu";
import {
	SidebarFooter as CnSidebarFooter,
	SidebarMenu,
	SidebarMenuButton,
	SidebarMenuItem,
} from "@repo/ui/components/sidebar";
import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";

const THEMES = [
	{ value: "light", label: "Light", icon: Sun },
	{ value: "dark", label: "Dark", icon: Moon },
	{ value: "system", label: "System", icon: Monitor },
];

const SidebarFooter = () => {
	const { theme, setTheme } = useTheme();
	const activeTheme = THEMES.find((item) => item.value === theme) ?? THEMES[0];

	return (
		<CnSidebarFooter>
			<SidebarMenu>
				<SidebarMenuItem>
					<DropdownMenu>
						<DropdownMenuTrigger
							render={
								<SidebarMenuButton>
									<activeTheme.icon className="size-4" />
									<span>Theme: {activeTheme.label}</span>
								</SidebarMenuButton>
							}
						></DropdownMenuTrigger>
						<DropdownMenuContent align="end" side="top" className="w-40">
							{THEMES.map((item) => (
								<DropdownMenuItem
									key={item.value}
									onClick={() => setTheme(item.value)}
									className="cursor-pointer"
								>
									<item.icon className="h-4 w-4" />
									<span>{item.label}</span>
									{theme === item.value && (
										<div className="bg-primary ml-auto h-2 w-2 rounded-full" />
									)}
								</DropdownMenuItem>
							))}
						</DropdownMenuContent>
					</DropdownMenu>
				</SidebarMenuItem>
			</SidebarMenu>
		</CnSidebarFooter>
	);
};

export default SidebarFooter;
