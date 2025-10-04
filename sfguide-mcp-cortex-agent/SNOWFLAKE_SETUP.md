# Snowflake MCP Server Setup Guide

## Required Environment Variables

To enable communication with Snowflake, you need to set up the following environment variables:

### 1. Create a `.env` file in the `sfguide-mcp-cortex-agent` directory with:

```bash
# Snowflake Configuration
SNOWFLAKE_PAT=your_programmatic_access_token_here
SNOWFLAKE_ACCOUNT_URL=https://your_account.snowflakecomputing.com

# Cortex Agent Configuration  
SEMANTIC_MODEL_FILE=path_to_your_semantic_model_file
CORTEX_SEARCH_SERVICE=your_cortex_search_service_name
```

### 2. Get Your Snowflake Programmatic Access Token (PAT)

1. Log into your Snowflake account
2. Go to Admin → Users & Roles
3. Click on your user account
4. Go to the "Security" tab
5. Click "Generate Token" to create a new Programmatic Access Token
6. Copy the token and use it as `SNOWFLAKE_PAT`

### 3. Get Your Snowflake Account URL

Your account URL format is typically:
- `https://[account_identifier].[region].snowflakecomputing.com`
- Example: `https://abc12345.us-east-1.snowflakecomputing.com`

### 4. Configure Database and Warehouse

The code currently uses hard-coded values:
- Database: `SALES_INTELLIGENCE`
- Warehouse: `SALES_INTELLIGENCE_WH`

If your setup uses different names, update these in `cortex_agents.py` lines 143-144.

### 5. Install Dependencies

```bash
cd sfguide-mcp-cortex-agent
pip install -e .
```

## Troubleshooting

### Common Issues:

1. **Missing Environment Variables**: The server will fail to start if `SNOWFLAKE_PAT` or `SNOWFLAKE_ACCOUNT_URL` are not set.

2. **Invalid Token**: Make sure your PAT is valid and has the necessary permissions.

3. **Wrong Account URL**: Ensure the account URL format is correct.

4. **Database/Warehouse Access**: Verify your PAT has access to the specified database and warehouse.

5. **Network Issues**: Check if your network allows outbound HTTPS connections to Snowflake.

## Testing the Connection

Once configured, you can test the MCP server by running:

```bash
cd sfguide-mcp-cortex-agent
python cortex_agents.py
```

The server should start without errors if the configuration is correct.
