function tableColumns(table) {
  if (Array.isArray(table?.columns)) {
    return table.columns
      .map((column) => (typeof column === 'string' ? column : column?.name))
      .filter(Boolean)
  }
  if (Array.isArray(table?.schema)) {
    return table.schema
      .map((column) => (Array.isArray(column) ? column[0] : column?.name))
      .filter(Boolean)
  }
  return []
}

export function fileTables(file) {
  const normalizedTables = file.normalization_result?.tables
  const profileTables = file.profile_result?.tables
  const tables = Array.isArray(normalizedTables) ? normalizedTables : profileTables
  if (!Array.isArray(tables)) return []
  return tables.map((table, index) => {
    const profileTable = Array.isArray(profileTables) ? profileTables[index] : null
    return {
      id: `${file.id}-${index}`,
      name: table.name || table.table_name || profileTable?.name || profileTable?.table_name || `Table ${index + 1}`,
      index,
      rowCount: table.row_count ?? profileTable?.row_count,
      columnCount: table.column_count ?? tableColumns(table).length,
      columns: tableColumns(table).length ? tableColumns(table) : tableColumns(profileTable),
    }
  })
}
