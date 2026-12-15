def run_graph(state: dict, *, access_token: str | None = None, project_id: str | None = None) -> dict:
    config = {
        "recursion_limit": RECURSION_LIMIT,
        "configurable": {"access_token": access_token, "project_id": project_id},
    }
    return app.invoke(state, config=config)