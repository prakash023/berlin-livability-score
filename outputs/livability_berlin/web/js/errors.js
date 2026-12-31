// Error messages for visitors are German. The technical message of the browser is only written to the console.
export function userError(text, cause) {
  const error = new Error(text, { cause });
  error.forVisitors = true;
  return error;
}

export const userText = (error, otherwise) => (error.forVisitors ? error.message : otherwise);
