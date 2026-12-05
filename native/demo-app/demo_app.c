/* Independently authored micro-application for confined Shell-route demos.
 * Writes a single oracle token to DOS Output(); no EXEC daemon path.
 */
#include <proto/dos.h>

int main(void)
{
	const char token[] = "ATEST_APP_OK\n";
	Write(Output(), (APTR)token, 12);
	return RETURN_OK;
}
