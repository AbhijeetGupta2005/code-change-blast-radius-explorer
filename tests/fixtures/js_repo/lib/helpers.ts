export type HelperShape = {
  ready: boolean;
};

export const helper = (): HelperShape => ({ ready: true });
export default helper;
