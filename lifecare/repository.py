class Repository:
    """User-scoped Supabase access; never use a service role in the web app."""
    def __init__(self, client):
        self.client = client

    def rows(self, table, columns="*", **filters):
        result = []
        start = 0
        while True:
            query = self.client.table(table).select(columns).order("id")
            for key, value in filters.items():
                query = query.eq(key, value)
            page = query.range(start, start + 499).execute().data or []
            result.extend(page)
            if len(page) < 500:
                return result
            start += 500

    def insert(self, table, **values):
        return self.client.table(table).insert(values).execute().data

    def update(self, table, id, **values):
        return self.client.table(table).update(values).eq("id", id).execute().data

    def rpc(self, name, **params):
        return self.client.rpc(name, params).execute().data
