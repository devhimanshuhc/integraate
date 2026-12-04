export interface DatabaseStatus {
	connected: boolean;
	pgvector_version: string | null;
}

export interface ApiHealth {
	status: "ok";
	database: DatabaseStatus;
}
